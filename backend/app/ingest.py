"""Document ingestion: PDF, images (OCR), spreadsheets, CSV."""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Optional

import pdfplumber
import pytesseract
from openpyxl import load_workbook
from pdf2image import convert_from_path
from PIL import Image


class IngestResult:
    def __init__(self, text: str, pages: int = 1, method: str = "native"):
        self.text = text
        self.pages = pages
        self.method = method


def ingest(path: Path) -> IngestResult:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _ingest_pdf(path)
    if suffix in (".png", ".jpg", ".jpeg", ".tiff", ".tif", ".webp"):
        return _ingest_image(path)
    if suffix in (".xlsx", ".xls"):
        return _ingest_spreadsheet(path)
    if suffix == ".csv":
        return _ingest_csv(path)
    raise ValueError(f"Unsupported file type: {suffix}")


def _ingest_pdf(path: Path) -> IngestResult:
    text_parts = []
    pages = 0
    with pdfplumber.open(path) as pdf:
        pages = len(pdf.pages)
        for page in pdf.pages:
            t = page.extract_text() or ""
            text_parts.append(t)
    native = "\n".join(text_parts).strip()
    if len(native) > 50:
        return IngestResult(native, pages, "pdfplumber")
    # Fallback to OCR
    images = convert_from_path(path, dpi=150)
    ocr_text = []
    for im in images:
        ocr_text.append(pytesseract.image_to_string(im))
    return IngestResult("\n".join(ocr_text), len(images), "tesseract")


def _ingest_image(path: Path) -> IngestResult:
    im = Image.open(path)
    text = pytesseract.image_to_string(im)
    return IngestResult(text, 1, "tesseract")


def _ingest_spreadsheet(path: Path) -> IngestResult:
    if path.suffix.lower() == ".xlsx":
        wb = load_workbook(path, data_only=True)
        lines = []
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                cells = [str(c) for c in row if c is not None]
                if cells:
                    lines.append(" | ".join(cells))
        return IngestResult("\n".join(lines), len(wb.worksheets), "openpyxl")
    # .xls via xlrd
    import xlrd
    wb = xlrd.open_workbook(path)
    lines = []
    for sheet in wb.sheets():
        for r in range(sheet.nrows):
            cells = [str(sheet.cell_value(r, c)) for c in range(sheet.ncols) if sheet.cell_value(r, c)]
            if cells:
                lines.append(" | ".join(cells))
    return IngestResult("\n".join(lines), wb.nsheets, "xlrd")


def _ingest_csv(path: Path) -> IngestResult:
    text = path.read_text(encoding="utf-8", errors="replace")
    # Detect separator
    sample = text[:1024]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        sep = dialect.delimiter
    except Exception:
        sep = ","
    lines = []
    for row in csv.reader(io.StringIO(text), delimiter=sep):
        if any(row):
            lines.append(" | ".join(row))
    return IngestResult("\n".join(lines), 1, "csv")
