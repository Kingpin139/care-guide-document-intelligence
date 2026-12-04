"""Run the full pipeline (ingest -> extract -> ground -> validate -> DB) over the labelled
dataset and write MEASURED metrics to eval/results/. Usage: python eval/run_eval.py"""
from __future__ import annotations

import json
import os
import platform
import shutil
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
TMP = Path(tempfile.mkdtemp(prefix="docintel-eval-"))
os.environ["DOCINTEL_DATA_DIR"] = str(TMP)
os.environ.pop("LLM_API_KEY", None) if "--llm" not in sys.argv else None

from app import config  # noqa: E402
from app.db import Document, SessionLocal, init_db  # noqa: E402
from app.extract import FIELDS, get_extractor, norm_text  # noqa: E402
from app.pipeline import process_document  # noqa: E402

DATA = ROOT / "eval" / "dataset"
OUTDIR = ROOT / "eval" / "results"


def same(field, pred, gt):
    if gt is None or pred is None:
        return pred is None and gt is None
    if field in ("subtotal", "tax", "total"):
        return abs(float(pred) - float(gt)) < 0.011
    if field in ("supplier_name", "customer_name", "invoice_number"):
        return norm_text(str(pred)) == norm_text(str(gt))
    return str(pred) == str(gt)


def group(fmt: str) -> str:
    if fmt.startswith("image") or fmt.startswith("pdf-scanned"):
        return "scanned/image (OCR)"
    if fmt == "pdf-digital":
        return "digital PDF"
    if fmt == "corrupted":
        return "corrupted"
    return "spreadsheet (xlsx/xls/csv)"


def pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def main():
    config.ensure_dirs()
    init_db()
    labels = json.loads((DATA / "labels.json").read_text())
    extractor = get_extractor()
    s = SessionLocal()
    rows = []
    wall0 = time.perf_counter()
    for L in labels:
        src = DATA / L["file"]
        dst = config.UPLOAD_DIR / src.name
        shutil.copy(src, dst)
        doc = Document(filename=src.name, stored_path=str(dst), file_type=src.suffix.lstrip("."),
                       sha256="eval", size_bytes=src.stat().st_size)
        s.add(doc)
        s.commit()
        t = time.perf_counter()
        status = process_document(doc.id, extractor)
        elapsed = (time.perf_counter() - t) * 1000
        s.expire_all()
        doc = s.get(Document, doc.id)
        rows.append({"file": L["file"], "format": L["format"], "group": group(L["format"]), "status": status,
                     "error": doc.error_message, "ms": round(elapsed, 1), "pages": doc.page_count,
                     "pred": doc.result.data if doc.result else None,
                     "issues": sorted({i.code for i in doc.issues}), "label": L})
    wall = time.perf_counter() - wall0

    # ------------------------------------------------------------ metrics
    field_ok = defaultdict(lambda: [0, 0])
    group_field_ok = defaultdict(lambda: [0, 0])
    wrong_nonnull = missed = 0
    doc_exact = doc_total = 0
    li = defaultdict(lambda: {"tp": 0, "pred": 0, "gt": 0, "count_match": 0, "docs": 0})
    val_tp = val_exp = 0
    clean_flagged = clean_total = 0
    per_doc = []
    for r in rows:
        L = r["label"]
        if L["expect_fail"]:
            continue
        gt, pred = L["ground_truth"], r["pred"] or {}
        doc_total += 1
        all_ok = True
        detail = {}
        for f in FIELDS:
            ok = same(f, pred.get(f), gt.get(f))
            field_ok[f][0] += ok; field_ok[f][1] += 1
            group_field_ok[r["group"]][0] += ok; group_field_ok[r["group"]][1] += 1
            if not ok:
                all_ok = False
                if pred.get(f) is None:
                    missed += 1
                else:
                    wrong_nonnull += 1
                detail[f] = {"pred": pred.get(f), "gt": gt.get(f)}
        g_items = [(norm_text(i["description"]), round(i["amount"], 2)) for i in gt["line_items"]]
        p_items = [(norm_text(i.get("description") or ""), round(i.get("amount") or 0, 2)) for i in pred.get("line_items", [])]
        rem = list(g_items)
        tp = 0
        for p in p_items:
            if p in rem:
                rem.remove(p); tp += 1
        stats = li[r["group"]]
        stats["tp"] += tp; stats["pred"] += len(p_items); stats["gt"] += len(g_items); stats["docs"] += 1
        stats["count_match"] += len(p_items) == len(g_items)
        if tp != len(g_items) or len(p_items) != len(g_items):
            all_ok = False
            detail["line_items"] = {"pred_count": len(p_items), "gt_count": len(g_items), "matched": tp}
        doc_exact += all_ok
        exp = set(L["expected_issues"])
        if exp:
            val_exp += len(exp); val_tp += len(exp & set(r["issues"]))
        else:
            clean_total += 1
            errs = [c for c in r["issues"] if c not in ("NO_LINE_ITEMS",)]
            clean_flagged += bool(set(errs) & {"TOTAL_MISMATCH", "SUBTOTAL_MISMATCH", "LINE_ITEM_MISMATCH", "DUPLICATE_INVOICE"})
        per_doc.append({"file": r["file"], "group": r["group"], "status": r["status"], "ms": r["ms"],
                        "all_fields_and_items_correct": all_ok, "errors": detail, "validation_issues": r["issues"],
                        "expected_issues": L["expected_issues"]})

    wrong = [d for d in per_doc if not d["all_fields_and_items_correct"]]
    right_clean = [d for d in per_doc if d["all_fields_and_items_correct"] and not d["expected_issues"]]
    review_routing = {
        "docs_with_any_extraction_error": len(wrong),
        "of_which_flagged_needs_review": sum(d["status"] == "needs_review" for d in wrong),
        "correct_docs_without_injected_issues": len(right_clean),
        "of_which_unnecessarily_flagged": sum(d["status"] == "needs_review" for d in right_clean),
    }
    non_corrupt = [r for r in rows if not r["label"]["expect_fail"]]
    corrupt = [r for r in rows if r["label"]["expect_fail"]]
    times = defaultdict(list)
    for r in rows:
        times[r["group"]].append(r["ms"])
    allt = [r["ms"] for r in non_corrupt]
    metrics = {
        "dataset": {"documents": len(rows), "non_corrupted": len(non_corrupt), "corrupted": len(corrupt),
                    "by_group": {g: len(v) for g, v in times.items()}},
        "extractor": extractor.name,
        "document_success_rate_pct": pct(sum(r["status"] in ("completed", "needs_review") for r in non_corrupt), len(non_corrupt)),
        "unexpected_failure_rate_pct": pct(sum(r["status"] == "failed" for r in non_corrupt), len(non_corrupt)),
        "overall_failure_rate_pct_all_docs": pct(sum(r["status"] == "failed" for r in rows), len(rows)),
        "corrupted_files_correctly_rejected_pct": pct(sum(r["status"] == "failed" for r in corrupt), len(corrupt)),
        "field_accuracy_pct": {f: pct(*v) for f, v in field_ok.items()},
        "field_accuracy_overall_pct": pct(sum(v[0] for v in field_ok.values()), sum(v[1] for v in field_ok.values())),
        "field_accuracy_by_group_pct": {g: pct(*v) for g, v in group_field_ok.items()},
        "field_errors": {"wrong_non_null_values": wrong_nonnull, "missed_values_returned_null": missed},
        "line_items_by_group": {g: {"precision_pct": pct(v["tp"], v["pred"]), "recall_pct": pct(v["tp"], v["gt"]),
                                    "docs_with_exact_item_count_pct": pct(v["count_match"], v["docs"])} for g, v in li.items()},
        "documents_fully_correct_pct": pct(doc_exact, doc_total),
        "validation": {"expected_issue_recall_pct": pct(val_tp, val_exp), "expected_issues": val_exp,
                       "clean_docs_with_false_consistency_error_pct": pct(clean_flagged, clean_total)},
        "manual_review_routing": review_routing,
        "processing_time_ms": {g: {"mean": round(statistics.mean(v), 1), "median": round(statistics.median(v), 1),
                                   "max": round(max(v), 1)} for g, v in times.items()},
        "processing_time_ms_all_non_corrupted": {"mean": round(statistics.mean(allt), 1),
                                                 "median": round(statistics.median(allt), 1),
                                                 "p95": round(sorted(allt)[int(0.95 * (len(allt) - 1))], 1)},
        "total_wall_clock_s": round(wall, 2),
        "environment": {"python": platform.python_version(), "machine": platform.machine(),
                        "cpus": os.cpu_count(), "sequential": True},
    }
    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (OUTDIR / "per_document.json").write_text(json.dumps(per_doc + [
        {"file": r["file"], "group": r["group"], "status": r["status"], "error": r["error"], "ms": r["ms"]} for r in corrupt], indent=2))
    print(json.dumps(metrics, indent=2))
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
