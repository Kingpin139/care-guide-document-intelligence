"""Document processing pipeline: ingest → extract → ground → validate → persist."""
from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import Document, SessionLocal
from app.extract import get_extractor, ground
from app.ingest import ingest
from app.validation import validate


def process_document(doc_id: int, extractor=None) -> str:
    s = SessionLocal()
    try:
        doc = s.get(Document, doc_id)
        if not doc:
            return "failed"
        doc.status = "processing"
        s.commit()

        path = Path(doc.stored_path)
        try:
            result = ingest(path)
            doc.page_count = result.pages
        except Exception as e:
            doc.status = "failed"
            doc.error_message = f"Ingest failed: {e}"
            s.commit()
            return "failed"

        extractor = extractor or get_extractor()
        raw = extractor.extract(result.text)
        grounded, conf, uncertain = ground(raw, result.text)

        issues = validate(grounded, doc)

        doc.result = {
            "data": grounded,
            "confidence": conf,
            "uncertain_fields": uncertain,
            "ingest_method": result.method,
        }
        doc.issues = [{"code": i, "message": m} for i, m in issues]
        doc.status = "needs_review" if issues or uncertain else "completed"
        s.commit()
        return doc.status
    except Exception as e:
        doc = s.get(Document, doc_id)
        if doc:
            doc.status = "failed"
            doc.error_message = str(e)
            s.commit()
        return "failed"
    finally:
        s.close()


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
