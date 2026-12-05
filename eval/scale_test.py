"""Scale test: measure throughput on 1000-page digital PDF and 10-page OCR."""
from __future__ import annotations

import time
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "scale"


def make_large_pdf(pages: int, path: Path):
    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(pages):
        c.setFont("Helvetica", 12)
        c.drawString(50, 750, f"INVOICE PAGE {i+1} of {pages}")
        c.drawString(50, 720, "Invoice #: SCALE-001")
        c.drawString(50, 700, "Date: 2026-12-05")
        c.drawString(50, 680, "Total: BDT 1,000.00")
        c.showPage()
    c.save()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    digital = OUT / "digital_1000.pdf"
    if not digital.exists():
        print("Generating 1000-page digital PDF...")
        make_large_pdf(1000, digital)

    print("Digital 1000-page ingest test...")
    t0 = time.perf_counter()
    from app.ingest import ingest
    r = ingest(digital)
    print(f"  pages={r.pages} method={r.method} time={time.perf_counter()-t0:.1f}s")

    print("Done. OCR scale test requires pre-generated scanned PDF (skipped in CI).")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT / "backend"))
    main()
