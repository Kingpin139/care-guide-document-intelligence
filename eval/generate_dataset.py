"""Generate a small, labelled, synthetic invoice dataset covering every supported format.

Everything is deterministic (seeded) so the evaluation is reproducible. Ground truth is
written to eval/dataset/labels.json. Note: this is SYNTHETIC data produced by templates in
this file; it is not a sample of real company documents (see EVALUATION.md limitations)."""
from __future__ import annotations

import io
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "dataset"
rng = random.Random(42)

SUPPLIERS = ["Meghna Office Supplies Ltd", "Padma Tech Solutions", "Rupsha Packaging Co", "Jamuna Traders",
             "Karnaphuli Logistics Ltd", "Surma Print House", "Teesta Electronics", "Blue Harbour Imports",
             "Northwind Stationers", "Delta Medical Supplies"]
CUSTOMERS = ["Care Guide Ltd", "Cottage Home Care", "Green Valley Clinic", "Apex Pharmacy", "Sunrise Hospital",
             "Dhaka Diagnostics", "Riverside Care Centre", "Lotus Health Services"]
ITEMS = ["Office Chair", "Printer Toner Cartridge", "A4 Paper Ream", "Wireless Mouse", "Surgical Gloves Box",
         "Hand Sanitizer Bottle", "Thermometer Digital", "Filing Cabinet", "LED Desk Lamp", "Whiteboard Marker Set",
         "Bed Sheet Cotton", "First Aid Kit", "Blood Pressure Monitor", "Delivery Charge", "Network Switch",
         "Cleaning Service", "Face Mask Pack", "Wheelchair Standard", "Stapler Heavy Duty", "Laptop Stand"]
CURRENCIES = ["BDT", "BDT", "BDT", "USD", "EUR"]


def money(x: float) -> str:
    return f"{x:,.2f}"


def make_invoice(i: int, n_items: int | None = None, template: int | None = None) -> dict:
    n_items = n_items or rng.randint(2, 7)
    cur = rng.choice(CURRENCIES)
    items = []
    for _ in range(n_items):
        q = rng.randint(1, 20)
        u = round(rng.uniform(5, 900) if cur != "BDT" else rng.uniform(50, 9000), 2)
        items.append({"description": rng.choice(ITEMS), "quantity": float(q), "unit_price": u, "amount": round(q * u, 2)})
    sub = round(sum(it["amount"] for it in items), 2)
    rate = rng.choice([0, 5, 7.5, 15])
    tax = round(sub * rate / 100, 2)
    d = date(2026, 1, 1) + timedelta(days=rng.randint(0, 320))
    return {"invoice_number": f"INV-2026-{1000 + i:04d}" if i % 3 else f"{rng.choice(['BL', 'TX', 'MS'])}/{2026}/{500 + i}",
            "invoice_date": d.isoformat(), "supplier_name": rng.choice(SUPPLIERS), "customer_name": rng.choice(CUSTOMERS),
            "subtotal": sub, "tax": tax, "tax_rate": rate, "total": round(sub + tax, 2), "currency": cur,
            "line_items": items, "template": template if template is not None else i % 3}


TPL = [
    {"title": "INVOICE", "no": "Invoice No:", "date": "Invoice Date:", "datefmt": lambda d: d.strftime("%d/%m/%Y"),
     "sup": "Supplier:", "cus": "Bill To:", "hdr": ["Description", "Qty", "Unit Price", "Amount"],
     "sub": "Subtotal:", "tax": "VAT ({r}%):", "tot": "Total:"},
    {"title": "TAX INVOICE", "no": "Invoice #:", "date": "Date:", "datefmt": lambda d: d.strftime("%d %B %Y"),
     "sup": "From:", "cus": "Customer:", "hdr": ["Item", "Quantity", "Rate", "Amount"],
     "sub": "Sub-total:", "tax": "Tax:", "tot": "Grand Total:"},
    {"title": "COMMERCIAL INVOICE", "no": "Bill Number:", "date": "Date of Issue:", "datefmt": lambda d: d.isoformat(),
     "sup": "Vendor:", "cus": "Sold To:", "hdr": ["Product Description", "Qty", "Price", "Line Total"],
     "sub": "Net Amount:", "tax": "Sales Tax:", "tot": "Amount Due:"},
]


def header_lines(inv: dict) -> list[str]:
    t = TPL[inv["template"]]
    d = date.fromisoformat(inv["invoice_date"])
    lines = [f"{t['no']} {inv['invoice_number']}", f"{t['date']} {t['datefmt'](d)}"]
    if inv["template"] == 2:
        lines.append(f"Due Date: {(d + timedelta(days=30)).isoformat()}")
    if inv.get("supplier_name"):
        lines.append(f"{t['sup']} {inv['supplier_name']}")
    if inv.get("customer_name"):
        lines.append(f"{t['cus']} {inv['customer_name']}")
    lines.append(f"Currency: {inv['currency']}")
    return lines


def total_lines(inv: dict) -> list[tuple[str, str]]:
    t, c = TPL[inv["template"]], inv["currency"]
    out = [(t["sub"], f"{c} {money(inv['subtotal'])}")]
    if inv.get("tax") is not None:
        out.append((t["tax"].format(r=inv["tax_rate"]), f"{c} {money(inv['tax'])}"))
    out.append((t["tot"], f"{c} {money(inv['printed_total'] if 'printed_total' in inv else inv['total'])}"))
    return out


def render_pdf(inv: dict, path: Path):
    t = TPL[inv["template"]]
    c = canvas.Canvas(str(path), pagesize=A4)
    W, H = A4
    page = 1
    rows = inv["line_items"]
    per_page = 22
    n_pages = max(1, -(-len(rows) // per_page))

    def page_header(first: bool):
        y = H - 60
        c.setFont("Helvetica-Bold", 18)
        c.drawString(50, y, t["title"] if first else f"{t['title']} (continued)")
        y -= 30
        c.setFont("Helvetica", 11)
        if first:
            for ln in header_lines(inv):
                c.drawString(50, y, ln)
                y -= 17
            y -= 10
        c.setFont("Helvetica-Bold", 11)
        h = t["hdr"]
        c.drawString(50, y, h[0]); c.drawRightString(370, y, h[1]); c.drawRightString(460, y, h[2]); c.drawRightString(550, y, h[3])
        c.line(50, y - 7, 550, y - 7)
        c.setFont("Helvetica", 11)
        return y - 20

    y = page_header(True)
    for idx, it in enumerate(rows):
        if idx and idx % per_page == 0:
            c.setFont("Helvetica", 9); c.drawString(50, 30, f"Page {page} of {n_pages}"); c.showPage(); page += 1
            y = page_header(False)
        qty = int(it["quantity"]) if float(it["quantity"]).is_integer() else it["quantity"]
        c.drawString(50, y, it["description"]); c.drawRightString(370, y, str(qty))
        c.drawRightString(460, y, money(it["unit_price"])); c.drawRightString(550, y, money(it["amount"]))
        y -= 18
    y -= 10
    c.line(330, y + 15, 550, y + 15)
    for lab, val in total_lines(inv):
        c.drawRightString(440, y, lab); c.drawRightString(550, y, val); y -= 18
    c.setFont("Helvetica", 9)
    c.drawString(50, 50, "Payment terms: 30 days. Thank you for your business.")
    if n_pages > 1:
        c.drawString(50, 30, f"Page {page} of {n_pages}")
    c.showPage()
    c.save()


def render_scan(inv: dict, path: Path, quality: str):
    from pdf2image import convert_from_path
    tmp = path.with_suffix(".tmp.pdf")
    render_pdf(inv, tmp)
    dpi = 150 if quality == "good" else 110
    pages = convert_from_path(str(tmp), dpi=dpi)
    tmp.unlink()
    out = []
    for im in pages:
        im = im.convert("L")
        angle = rng.uniform(-1.0, 1.0) if quality == "good" else rng.uniform(-2.0, 2.0)
        im = im.rotate(angle, expand=True, fillcolor=255)
        if quality == "poor":
            im = im.filter(ImageFilter.GaussianBlur(0.8))
            px = im.load()
            w, h = im.size
            for _ in range(int(w * h * 0.004)):          # salt-and-pepper noise
                px[rng.randrange(w), rng.randrange(h)] = rng.choice([0, 255])
        out.append(im)
    ext = path.suffix.lower()
    if ext == ".pdf":
        out[0].save(path, save_all=True, append_images=out[1:], resolution=dpi)
    elif ext in (".jpg", ".jpeg"):
        out[0].save(path, quality=35 if quality == "poor" else 80)
    elif ext in (".tif", ".tiff"):
        out[0].save(path, save_all=True, append_images=out[1:], compression="tiff_lzw")
    else:
        out[0].save(path)


def sheet_rows(inv: dict, items_separate: bool = False):
    t = TPL[inv["template"]]
    head = [[ln.split(":", 1)[0], ln.split(":", 1)[1].strip()] for ln in header_lines(inv)]
    head[1][1] = inv["invoice_date"]
    items = [t["hdr"]] + [[it["description"], it["quantity"], it["unit_price"], it["amount"]] for it in inv["line_items"]]
    tots = [[lab.rstrip(":"), float(val.split()[-1].replace(",", ""))] for lab, val in total_lines(inv)]
    return head, items, tots


def write_xlsx(inv: dict, path: Path, items_separate: bool):
    from openpyxl import Workbook
    head, items, tots = sheet_rows(inv)
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoice"
    for r in head:
        ws.append(r)
    ws.append([])
    if items_separate:
        ws2 = wb.create_sheet("Items")
        for r in items:
            ws2.append(r)
        for r in tots:
            ws2.append(r)
    else:
        for r in items + [[]] + tots:
            ws.append(r)
    notes = wb.create_sheet("Notes")
    notes.append(["Prepared by accounts department. Internal reference only."])
    wb.save(path)


def write_xls(inv: dict, path: Path):
    import xlwt
    head, items, tots = sheet_rows(inv)
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Invoice")
    r = 0
    for row in head + [[]] + items + [[]] + tots:
        for c, v in enumerate(row):
            ws.write(r, c, v)
        r += 1
    wb.add_sheet("Notes").write(0, 0, "Prepared by accounts department.")
    wb.save(str(path))


def write_csv(inv: dict, path: Path, sep: str):
    head, items, tots = sheet_rows(inv)
    lines = [sep.join(str(x) for x in row) for row in head + [[]] + items + [[]] + tots]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def label(inv: dict, fname: str, fmt: str, expect_issues=(), expect_fail=False) -> dict:
    gt = {k: inv.get(k) for k in ["invoice_number", "invoice_date", "supplier_name", "customer_name",
                                  "subtotal", "tax", "currency"]}
    gt["total"] = inv.get("printed_total", inv["total"])
    gt["line_items"] = inv["line_items"]
    return {"file": fname, "format": fmt, "expect_fail": expect_fail, "expected_issues": list(expect_issues),
            "ground_truth": None if expect_fail else gt}


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    labels, i = [], 0

    def nxt(**kw):
        nonlocal i
        i += 1
        return make_invoice(i, **kw)

    # Digital PDFs (incl. two multi-page and three with injected errors)
    for k in range(10):
        inv = nxt(n_items=45 if k in (0, 1) else None)
        issues = []
        if k == 7:
            inv["printed_total"] = round(inv["total"] + 100, 2); issues = ["TOTAL_MISMATCH"]
        if k == 8:
            inv["line_items"][0]["amount"] = round(inv["line_items"][0]["amount"] + 10, 2)
            issues = ["LINE_ITEM_MISMATCH", "SUBTOTAL_MISMATCH"]
        if k == 9:
            inv["customer_name"] = None; issues = ["MISSING_FIELD"]
        f = f"digital_{k:02d}.pdf"; render_pdf(inv, OUT / f); labels.append(label(inv, f, "pdf-digital", issues))
        if k == 3:
            dup = dict(inv, template=(inv["template"] + 1) % 3)  # same invoice, other layout -> duplicate
    # Duplicate of digital_03 sent again as CSV
    f = "duplicate_of_digital_03.csv"; write_csv(dup, OUT / f, ","); labels.append(label(dup, f, "csv", ["DUPLICATE_INVOICE"]))
    # Scanned PDFs (image-only)
    for k, q in enumerate(["good", "good", "poor"]):
        inv = nxt(); f = f"scanned_{k:02d}.pdf"; render_scan(inv, OUT / f, q); labels.append(label(inv, f, f"pdf-scanned-{q}"))
    # Images
    for k, (ext, q) in enumerate([(".png", "good"), (".png", "good"), (".png", "poor"), (".jpg", "good"),
                                  (".jpg", "poor"), (".jpg", "poor"), (".tiff", "good"), (".tiff", "poor")]):
        inv = nxt(); f = f"image_{k:02d}{ext}"; render_scan(inv, OUT / f, q); labels.append(label(inv, f, f"image-{q}"))
    # Spreadsheets
    for k in range(5):
        inv = nxt(); f = f"sheet_{k:02d}.xlsx"; write_xlsx(inv, OUT / f, items_separate=(k % 2 == 1))
        labels.append(label(inv, f, "xlsx"))
    for k in range(2):
        inv = nxt(); f = f"sheet_{k:02d}.xls"; write_xls(inv, OUT / f); labels.append(label(inv, f, "xls"))
    for k, sep in enumerate([",", ";", ",", "\t"]):
        inv = nxt(); f = f"table_{k:02d}.csv"; write_csv(inv, OUT / f, sep); labels.append(label(inv, f, "csv"))
    # Corrupted files
    good = (OUT / "digital_02.pdf").read_bytes()
    (OUT / "corrupt_truncated.pdf").write_bytes(good[: len(good) // 3])
    (OUT / "corrupt_random.png").write_bytes(bytes(rng.randrange(256) for _ in range(4096)))
    (OUT / "corrupt_broken.xlsx").write_bytes(b"PK\x03\x04" + bytes(rng.randrange(256) for _ in range(2048)))
    for f in ["corrupt_truncated.pdf", "corrupt_random.png", "corrupt_broken.xlsx"]:
        labels.append({"file": f, "format": "corrupted", "expect_fail": True, "expected_issues": [], "ground_truth": None})
    (OUT / "labels.json").write_text(json.dumps(labels, indent=2))
    print(f"wrote {len(labels)} labelled files to {OUT}")


if __name__ == "__main__":
    main()
