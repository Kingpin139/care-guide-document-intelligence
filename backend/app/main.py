"""FastAPI application entry point."""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.db import Document, SessionLocal, init_db
from app.pipeline import compute_sha256, process_document

app = FastAPI(title="Document Intelligence", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@app.on_event("startup")
def startup():
    init_db()


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    config.ensure_dirs()
    dest = config.UPLOAD_DIR / file.filename
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    sha = compute_sha256(dest)
    s = SessionLocal()
    doc = Document(
        filename=file.filename,
        stored_path=str(dest),
        file_type=Path(file.filename).suffix.lstrip("."),
        sha256=sha,
        size_bytes=dest.stat().st_size,
    )
    s.add(doc)
    s.commit()
    s.refresh(doc)
    status = process_document(doc.id)
    s.refresh(doc)
    return {"id": doc.id, "status": status, "filename": doc.filename}


@app.get("/api/documents")
def list_documents():
    s = SessionLocal()
    docs = s.query(Document).order_by(Document.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "status": d.status,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "page_count": d.page_count,
        }
        for d in docs
    ]


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: int):
    s = SessionLocal()
    d = s.get(Document, doc_id)
    if not d:
        raise HTTPException(404)
    return {
        "id": d.id,
        "filename": d.filename,
        "status": d.status,
        "page_count": d.page_count,
        "error_message": d.error_message,
        "result": d.result,
        "issues": d.issues,
        "audit": d.audit,
    }


@app.post("/api/documents/{doc_id}/correct")
def correct_field(doc_id: int, field: str, value: str):
    s = SessionLocal()
    d = s.get(Document, doc_id)
    if not d or not d.result:
        raise HTTPException(404)
    data = d.result.get("data") or {}
    old = data.get(field)
    data[field] = value
    d.result = {**d.result, "data": data}
    audit = d.audit or []
    audit.append({"field": field, "old": old, "new": value})
    d.audit = audit
    # Re-validate
    from app.validation import validate
    issues = validate(data, d)
    d.issues = [{"code": i, "message": m} for i, m in issues]
    d.status = "needs_review" if issues else "completed"
    s.commit()
    return {"status": d.status, "issues": d.issues}


@app.get("/api/search")
def search(q: str = ""):
    s = SessionLocal()
    docs = s.query(Document).filter(Document.status.in_(["completed", "needs_review"])).all()
    results = []
    ql = q.lower()
    for d in docs:
        data = (d.result or {}).get("data") or {}
        blob = " ".join(str(v) for v in data.values() if v).lower()
        if ql in blob or not q:
            results.append({"id": d.id, "filename": d.filename, "status": d.status})
    return results


# Serve frontend
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="static")


@app.get("/health")
def health():
    return {"status": "ok"}
