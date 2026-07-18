from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class VersionResponse(BaseModel):
    id: str
    uploaded_at: str
    filename: str
    label: str = ""
    summary: Optional[str] = None


class VersionListResponse(BaseModel):
    company: str
    current: str
    versions: List[VersionResponse]


class FindingResponse(BaseModel):
    status: str
    old_rule_id: Optional[str] = None
    old_rule_text: Optional[str] = None
    new_rule_id: Optional[str] = None
    new_rule_text: Optional[str] = None
    counterexample: Optional[Dict[str, Any]] = None
    detail: str = ""
    summary: Optional[str] = None


class CompareResponse(BaseModel):
    company: str
    old_version: str
    new_version: str
    counts: Dict[str, int]
    findings: List[FindingResponse]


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
    policy_version: Optional[str] = None


class ChatHistoryMessage(BaseModel):
    role: str
    text: str
    lane: Optional[str] = None
    trust_verified: bool = False
    timestamp: float


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: List[ChatHistoryMessage]
