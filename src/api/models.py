"""
src/api/models.py  —  Pydantic request/response models for the API.

Mirrors the schema.py dataclasses but as Pydantic models for FastAPI
serialization. Keeps the API contract explicit and separate from the
internal data flow.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── Audit ────────────────────────────────────────────────────────────────

class AuditRunRequest(BaseModel):
    company: str = Field(default="meridian_goods", description="Company folder name")


class FindingResponse(BaseModel):
    status: str
    policy_rule_id: Optional[str] = None
    policy_rule_text: Optional[str] = None
    bot_rule_id: Optional[str] = None
    bot_rule_text: Optional[str] = None
    counterexample: Optional[Dict[str, Any]] = None
    detail: str = ""


class AuditSummaryResponse(BaseModel):
    id: str
    company: str
    findings_count: int
    counts: Dict[str, int]
    findings: List[FindingResponse]


class AuditReportResponse(BaseModel):
    id: str
    company: str
    markdown: str
    html: str


# ── Chat ─────────────────────────────────────────────────────────────────

class ChatMessageRequest(BaseModel):
    session_id: Optional[str] = None
    company: str = "meridian_goods"
    message: str


class ChatMessageResponse(BaseModel):
    session_id: str
    reply: str
    lane: str
    trust_verified: bool = False
    counterexample: Optional[Dict[str, Any]] = None
    facts: Dict[str, Any] = {}
    missing_variables: List[str] = []


class ChatHistoryMessage(BaseModel):
    role: str
    text: str
    lane: Optional[str] = None
    trust_verified: bool = False
    timestamp: float


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: List[ChatHistoryMessage]
