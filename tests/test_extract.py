import json

import httpx
import pytest
from app.extract import LLMExtractor, RuleBasedExtractor, find_dates, ground, parse_money
from app.ingest import ingest

TEXT = """TAX INVOICE
Invoice #: INV-77
Date: 14 March 2026
From: Acme Supplies Ltd
Customer: Care Guide Ltd
Item | Quantity | Rate | Amount
Widget A | 2 | 1,000.00 | 2,000.00
Widget B | 1 | 500.50 | 500.50
Sub-total: BDT 2,500.50
Tax: BDT 375.08
Grand Total: BDT 2,875.58"""


def test_rule_extractor_fields():
    d = RuleBasedExtractor().extract(TEXT)
    assert d["invoice_number"] == "INV-77"
    assert d["invoice_date"] == "2026-03-14"
    assert d["supplier_name"] == "Acme Supplies Ltd"
    assert d["customer_name"] == "Care Guide Ltd"
    assert (d["subtotal"], d["tax"], d["total"], d["currency"]) == (2500.50, 375.08, 2875.58, "BDT")
    assert [i["amount"] for i in d["line_items"]] == [2000.0, 500.5]


def test_missing_fields_stay_null():
    text = "\n".join(l for l in TEXT.splitlines() if not l.startswith(("Customer", "Tax")))
    d, conf, _ = ground(RuleBasedExtractor().extract(text), text)
    assert d["customer_name"] is None and d["tax"] is None
    assert "customer_name" in d["missing_fields"] and conf["customer_name"] == 0.0


def test_grounding_removes_invented_values():
    invented = {"invoice_number": "INV-99999", "invoice_date": "2026-03-14", "supplier_name": "Acme Supplies Ltd",
                "customer_name": "Someone Else", "subtotal": 2500.50, "tax": 1.23, "total": 2875.58,
                "currency": "BDT", "line_items": [{"description": "Ghost", "quantity": 9, "unit_price": 9.99, "amount": 89.91}]}
    d, conf, uncertain = ground(invented, TEXT)
    assert d["invoice_number"] is None and d["customer_name"] is None and d["tax"] is None
    assert set(uncertain) >= {"invoice_number", "customer_name", "tax", "line_items"}
    assert d["line_items"] == [] and d["supplier_name"] == "Acme Supplies Ltd"


def test_helpers():
    assert parse_money("BDT 1,234.50") == 1234.5
    assert find_dates("Date: 05/02/2026") == ["2026-02-05"]   # day-first
    assert find_dates("March 4, 2026") == ["2026-03-04"]


@pytest.mark.parametrize("name", ["digital_04.pdf", "sheet_02.xlsx", "table_02.csv", "scanned_00.pdf"])
def test_extraction_matches_labels(dataset, labels, name):
    text = ingest(dataset / name).text
    d, _, _ = ground(RuleBasedExtractor().extract(text), text)
    gt = labels[name]["ground_truth"]
    for f in ("invoice_number", "invoice_date", "currency"):
        assert d[f] == gt[f], f
    assert abs(d["total"] - gt["total"]) < 0.01


def test_llm_extractor_with_mock_api():
    payload = {"invoice_number": "INV-77", "invoice_date": "2026-03-14", "supplier_name": "Acme Supplies Ltd",
               "customer_name": "Care Guide Ltd", "subtotal": 2500.5, "tax": 375.08, "total": 2875.58,
               "currency": "BDT", "line_items": [{"description": "Widget A", "quantity": 2, "unit_price": 1000, "amount": 2000}]}
    seen = {}

    def handler(request: httpx.Request):
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})

    ex = LLMExtractor("sk-test", "https://llm.example/v1", "test-model", client=httpx.Client(transport=httpx.MockTransport(handler)))
    d = ex.extract(TEXT)
    assert d["total"] == 2875.58 and d["line_items"][0]["amount"] == 2000
    assert seen["body"]["temperature"] == 0 and seen["auth"] == "Bearer sk-test"
    assert "never compute, guess or invent" in seen["body"]["messages"][0]["content"]


def test_llm_long_document_is_clipped():
    ex = LLMExtractor("k", "u", "m", max_chars=100)
    clipped = ex._clip("A" * 500 + "TOTALS")
    assert len(clipped) < 200 and clipped.endswith("TOTALS")
