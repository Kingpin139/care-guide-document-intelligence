"""Validation rules for extracted invoices."""
from __future__ import annotations

from typing import Any

from app.db import Document, SessionLocal


def validate(data: dict, doc: Document) -> list[tuple[str, str]]:
    issues = []
    items = data.get("line_items") or []
    subtotal = data.get("subtotal")
    tax = data.get("tax") or 0
    total = data.get("total")

    # Line item sum vs subtotal
    if items and subtotal is not None:
        item_sum = round(sum(i.get("amount") or 0 for i in items), 2)
        if abs(item_sum - subtotal) > 0.05:
            issues.append(("SUBTOTAL_MISMATCH", f"Line items sum {item_sum} != subtotal {subtotal}"))

    # Subtotal + tax vs total
    if subtotal is not None and total is not None:
        expected = round(subtotal + tax, 2)
        if abs(expected - total) > 0.05:
            issues.append(("TOTAL_MISMATCH", f"Subtotal+tax {expected} != total {total}"))

    # Individual line consistency
    for i, item in enumerate(items):
        q = item.get("quantity") or 0
        p = item.get("unit_price") or 0
        a = item.get("amount") or 0
        if abs(round(q * p, 2) - a) > 0.05:
            issues.append(("LINE_ITEM_MISMATCH", f"Item {i+1}: qty*price != amount"))

    # Missing critical fields
    for f in ("invoice_number", "invoice_date", "total"):
        if not data.get(f):
            issues.append(("MISSING_FIELD", f"Missing {f}"))

    # Duplicate detection (simple: same invoice number + supplier)
    if data.get("invoice_number") and data.get("supplier_name"):
        s = SessionLocal()
        try:
            existing = s.query(Document).filter(
                Document.id != doc.id,
                Document.status.in_(["completed", "needs_review"]),
            ).all()
            for other in existing:
                od = (other.result or {}).get("data") or {}
                if (od.get("invoice_number") == data["invoice_number"] and
                        od.get("supplier_name") == data["supplier_name"]):
                    issues.append(("DUPLICATE_INVOICE", f"Duplicate of document {other.id}"))
                    break
        finally:
            s.close()

    return issues
