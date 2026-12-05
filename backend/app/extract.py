"""Extraction logic: rule-based + optional LLM, grounding, helpers."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Optional

import httpx

FIELDS = [
    "invoice_number", "invoice_date", "supplier_name", "customer_name",
    "subtotal", "tax", "total", "currency", "line_items"
]


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def parse_money(s: str) -> Optional[float]:
    if not s:
        return None
    m = re.search(r"([A-Z]{3})?\s*([\d,]+\.?\d*)", str(s).replace(",", ""))
    if m:
        try:
            return float(m.group(2))
        except ValueError:
            return None
    return None


def find_dates(text: str) -> list[str]:
    patterns = [
        r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b",  # DD/MM/YYYY or MM/DD
        r"\b(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})\b",  # YYYY-MM-DD
        r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b",
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})\b",
    ]
    months = {m: i for i, m in enumerate(
        "January February March April May June July August September October November December".split(), 1)}
    found = []
    for pat in patterns:
        for m in re.finditer(pat, text, re.I):
            g = m.groups()
            try:
                if len(g) == 3 and g[1].isdigit():
                    if int(g[0]) > 12:  # day-first
                        d = datetime(int(g[2]), int(g[1]), int(g[0]))
                    else:
                        d = datetime(int(g[2]), int(g[0]), int(g[1]))
                elif len(g) == 3 and not g[1].isdigit():
                    d = datetime(int(g[2]), months[g[1].title()], int(g[0]))
                else:
                    d = datetime(int(g[2]), months[g[0].title()], int(g[1]))
                found.append(d.strftime("%Y-%m-%d"))
            except Exception:
                continue
    return list(dict.fromkeys(found))


class RuleBasedExtractor:
    name = "rule-based"

    def extract(self, text: str) -> dict:
        d: dict[str, Any] = {f: None for f in FIELDS}
        d["line_items"] = []

        # Invoice number
        for pat in [r"Invoice\s*(?:#|No\.?|Number)?:?\s*([A-Z0-9/\-]+)", r"Bill\s*Number:?\s*([A-Z0-9/\-]+)"]:
            m = re.search(pat, text, re.I)
            if m:
                d["invoice_number"] = m.group(1).strip()
                break

        # Dates
        dates = find_dates(text)
        if dates:
            d["invoice_date"] = dates[0]

        # Parties
        for label, key in [("From:|Supplier:|Vendor:", "supplier_name"), ("Customer:|Bill To:|Sold To:", "customer_name")]:
            m = re.search(rf"(?:{label})\s*(.+)", text, re.I)
            if m:
                d[key] = m.group(1).split("\n")[0].strip()

        # Currency
        m = re.search(r"Currency:?\s*([A-Z]{3})", text, re.I)
        if m:
            d["currency"] = m.group(1).upper()

        # Totals
        for label, key in [("Sub[- ]?total", "subtotal"), ("Tax|VAT", "tax"), ("Grand Total|Total|Amount Due", "total")]:
            m = re.search(rf"{label}[:\s]*([A-Z]{{3}})?\s*([\d,]+\.?\d*)", text, re.I)
            if m:
                val = parse_money(m.group(0))
                if val is not None:
                    d[key] = val
                    if m.group(1):
                        d["currency"] = m.group(1).upper()

        # Line items (simple table heuristic)
        lines = text.splitlines()
        in_table = False
        for line in lines:
            if re.search(r"(Description|Item|Product).*(Qty|Quantity).*(Price|Rate|Amount)", line, re.I):
                in_table = True
                continue
            if in_table and re.search(r"(Sub[- ]?total|Total|Tax)", line, re.I):
                break
            if in_table:
                parts = re.split(r"\s{2,}|\|", line.strip())
                if len(parts) >= 3:
                    try:
                        desc = parts[0].strip()
                        qty = float(parts[1]) if parts[1].replace(".", "").isdigit() else 1.0
                        price = parse_money(parts[-2]) or 0.0
                        amount = parse_money(parts[-1]) or (qty * price)
                        if desc and amount:
                            d["line_items"].append({
                                "description": desc,
                                "quantity": qty,
                                "unit_price": price,
                                "amount": amount,
                            })
                    except Exception:
                        continue

        if not d["currency"]:
            d["currency"] = "BDT"
        return d


class LLMExtractor:
    name = "llm"

    def __init__(self, api_key: str, base_url: str, model: str, max_chars: int = 12000, client: Optional[httpx.Client] = None):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.max_chars = max_chars
        self.client = client or httpx.Client(timeout=60.0)

    def _clip(self, text: str) -> str:
        if len(text) <= self.max_chars:
            return text
        head = text[: self.max_chars // 2]
        tail = text[-self.max_chars // 2 :]
        return head + "\n...\n" + tail

    def extract(self, text: str) -> dict:
        clipped = self._clip(text)
        prompt = (
            "Extract structured invoice fields from the text below. "
            "Return ONLY valid JSON with keys: invoice_number, invoice_date (YYYY-MM-DD), "
            "supplier_name, customer_name, subtotal, tax, total, currency, line_items "
            "(array of {description, quantity, unit_price, amount}). "
            "Never compute, guess or invent values. Use null for missing fields. "
            "line_items must only contain items explicitly present."
        )
        resp = self.client.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": clipped},
                ],
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {f: None for f in FIELDS}


def get_extractor():
    from app import config
    if config.LLM_API_KEY:
        return LLMExtractor(config.LLM_API_KEY, config.LLM_BASE_URL, config.LLM_MODEL)
    return RuleBasedExtractor()


def ground(extracted: dict, source_text: str) -> tuple[dict, dict, list]:
    """Verify every extracted value appears in the source text. Drop inventions."""
    text_norm = norm_text(source_text)
    conf = {}
    uncertain = []
    out = dict(extracted)

    def present(val) -> bool:
        if val is None:
            return False
        if isinstance(val, (int, float)):
            return str(val) in source_text or f"{val:,.2f}" in source_text
        return norm_text(str(val)) in text_norm

    for f in ("invoice_number", "invoice_date", "supplier_name", "customer_name", "currency"):
        if not present(out.get(f)):
            out[f] = None
            conf[f] = 0.0
            uncertain.append(f)
        else:
            conf[f] = 1.0

    for f in ("subtotal", "tax", "total"):
        if out.get(f) is not None and not present(out[f]):
            out[f] = None
            conf[f] = 0.0
            uncertain.append(f)
        else:
            conf[f] = 1.0 if out.get(f) is not None else 0.0

    # Line items
    kept = []
    for item in out.get("line_items") or []:
        if present(item.get("description")) and present(item.get("amount")):
            kept.append(item)
    if len(kept) != len(out.get("line_items") or []):
        uncertain.append("line_items")
    out["line_items"] = kept
    conf["line_items"] = 1.0 if kept else 0.0

    missing = [f for f in FIELDS if f != "line_items" and out.get(f) is None]
    out["missing_fields"] = missing
    return out, conf, uncertain
