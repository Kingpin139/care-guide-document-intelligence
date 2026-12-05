# Architecture

## Pipeline

```
Upload → Ingest (pdfplumber / Tesseract / openpyxl / xlrd / CSV)
       → Extract (RuleBased or optional LLM)
       → Ground (verify every value against source text)
       → Validate (accounting consistency + duplicate check)
       → Persist (SQLite)
       → needs_review | completed | failed
```

## Key Decisions

- **Grounding first**: Every extracted field is checked against the raw text. Hallucinations are dropped and flagged.
- **Dual extractor**: Deterministic rules by default; optional OpenAI-compatible LLM when `LLM_API_KEY` is set.
- **Human-in-the-loop**: Field corrections are audited and trigger re-validation.
- **SQLite**: Sufficient for the assessment scope; schema is simple and portable.

## Database Schema

- `documents`: id, filename, stored_path, file_type, sha256, size_bytes, status, page_count, error_message, result (JSON), issues (JSON), audit (JSON), timestamps.

## Frontend

React + Vite SPA served by FastAPI static mount. Upload, list, detail view with extracted data, issues, and audit trail.
