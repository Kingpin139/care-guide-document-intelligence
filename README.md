# AI-Powered Document Intelligence System

**Care Guide AI Engineer Assessment Task**  
Submitted by: Tanvir Mahtab

A production-oriented invoice processing pipeline that ingests multi-format documents (digital PDFs, scanned PDFs/images via OCR, XLS/XLSX, CSV), extracts structured fields with grounding, validates accounting consistency, routes exceptions for human review, and supports semantic + keyword search.

## Features

- **Multi-format ingestion**: pdfplumber + Tesseract OCR, openpyxl/xlrd, CSV (comma/semicolon/tab)
- **Dual extraction**: Rule-based heuristics + optional LLM (OpenAI-compatible)
- **Grounding**: Every extracted value is verified against source text (prevents hallucinations)
- **Validation rules**: TOTAL_MISMATCH, LINE_ITEM_MISMATCH, SUBTOTAL_MISMATCH, MISSING_FIELD, DUPLICATE_INVOICE
- **Human-in-the-loop**: Per-field correction with full audit trail + automatic re-validation
- **Search**: Keyword filters + semantic search
- **Evaluation harness**: Deterministic synthetic dataset with injected errors, multi-page, poor OCR, corrupted files
- **Live UI**: React + FastAPI, real-time status, OpenAPI docs

## Quick Start

```bash
# One-command start (creates venv, installs deps, builds frontend if needed, serves on :8000)
chmod +x run.sh
./run.sh
```

Open http://localhost:8000

### Manual

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd frontend && npm install && npm run build
cd ../backend && uvicorn app.main:app --reload --port 8000
```

## Architecture

```
Upload → Ingest (text + OCR) → Extract (rule/LLM) → Ground → Validate → Persist
                                      ↓
                                 needs_review / completed / failed
```

- **Backend**: FastAPI, SQLAlchemy, SQLite
- **Frontend**: React (Vite)
- **OCR**: Tesseract via pdf2image
- **Optional LLM**: Any OpenAI-compatible endpoint (set `LLM_API_KEY`)

## Evaluation

```bash
python eval/generate_dataset.py   # creates labelled synthetic invoices
python eval/run_eval.py           # full pipeline metrics → eval/results/metrics.json
python eval/scale_test.py         # 1000-page digital + 10-page OCR throughput
```

Metrics include field accuracy, line-item precision/recall, validation recall, review routing quality, and processing time by format.

## AI Assistance Disclosure

This project was developed with assistance from Grok (xAI). Key prompts and design decisions are documented in the original submission package. All extraction, validation, grounding, and evaluation logic is original.

## Portfolio

- Hybrid Fraud Intelligence (GNN): https://github.com/Kingpin139/hybrid-fraud-intelligence
- Outfit apparel brand: https://www.facebook.com/share/19tCai1X2J/

## Contact

Tanvir Mahtab  
tanvir2000139@gmail.com  
+880 1997-015544
