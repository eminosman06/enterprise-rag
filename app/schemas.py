from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Principal(BaseModel):
    username: str
    groups: list[str] = Field(default_factory=list)
    clearance: int = 0
    is_admin: bool = False


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    groups: list[str] = Field(default_factory=list)
    clearance: int = Field(default=0, ge=0, le=5)
    is_admin: bool = False


class AclUpdate(BaseModel):
    groups: list[str] | None = None
    classification: int | None = Field(default=None, ge=0, le=5)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    document_ids: list[str] | None = None


class Citation(BaseModel):
    source_id: str
    doc_id: str
    document: str
    version: int
    page: int
    section: str
    snippet: str


class AnswerResponse(BaseModel):
    status: Literal["answered", "insufficient_evidence", "denied"]
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    mode: Literal["llm", "extractive", "none"] = "none"
    latency_ms: int = 0
