"""Application configuration."""
from __future__ import annotations

import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DOCINTEL_DATA_DIR", Path.home() / ".docintel"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "docintel.db"

LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
