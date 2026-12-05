"""Database models and session management."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app import config

engine = create_engine(f"sqlite:///{config.DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    filename = Column(String, nullable=False)
    stored_path = Column(String, nullable=False)
    file_type = Column(String)
    sha256 = Column(String)
    size_bytes = Column(Integer)
    status = Column(String, default="uploaded")  # uploaded | processing | completed | needs_review | failed
    page_count = Column(Integer)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # JSON stored as text for simplicity
    _result = Column("result", Text)
    _issues = Column("issues", Text)
    _audit = Column("audit", Text)

    @property
    def result(self) -> Optional[dict]:
        return json.loads(self._result) if self._result else None

    @result.setter
    def result(self, value: Optional[dict]) -> None:
        self._result = json.dumps(value) if value is not None else None

    @property
    def issues(self) -> list:
        return json.loads(self._issues) if self._issues else []

    @issues.setter
    def issues(self, value: list) -> None:
        self._issues = json.dumps(value) if value else None

    @property
    def audit(self) -> list:
        return json.loads(self._audit) if self._audit else []

    @audit.setter
    def audit(self, value: list) -> None:
        self._audit = json.dumps(value) if value else None


def init_db() -> None:
    config.ensure_dirs()
    Base.metadata.create_all(bind=engine)
