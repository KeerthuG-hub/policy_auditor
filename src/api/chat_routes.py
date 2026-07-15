"""
src/api/chat_routes.py

POST /chat/message      — Stages 7–11
GET  /chat/history/{id} — session transcript
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from src.api.models import (
    ChatHistoryMessage,
    ChatHistoryResponse,
    ChatMessageRequest,
    ChatMessageResponse,
)
from src.core.schema import ChatTurn, Lane
from src.core.variables import VariableRegistry
from src.live.completeness import check_completeness, generate_clarifying_question
from src.live.extract_facts import extract_facts
from src.live.lanes import run_handoff_lane, run_standard_lane, run_verified_lane
from src.live.phrasing import phrase_response
from src.live.router import route

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# In-memory session state
_sessions: Dict[str, List[ChatTurn]] = {}
_unverified_counts: Dict[str, int] = {}


@router.post("/message", response_model=ChatMessageResponse)
def send_message(req: ChatMessageRequest) -> ChatMessageResponse:
    """Process a user message through Stages 7–11."""
    session_id = req.session_id or uuid.uuid4().hex[:12]

    if session_id not in _sessions:
        _sessions[session_id] = []
        _unverified_counts[session_id] = 0

    # Record user turn
    user_turn = ChatTurn(session_id=session_id, role="customer", text=req.message)
    _sessions[session_id].append(user_turn)

    # Load variable registry (from prior audit, if available)
    registry_path = _REPO_ROOT / "data" / req.company / "variables.json"
    registry = VariableRegistry(registry_path)

    # Stage 7: extract facts
    fact_set = extract_facts(_sessions[session_id], registry)

    # Stage 8: completeness check
    # In a full implementation, required_vars would come from matching
    # the user's topic to a specific rule's variables. For now, check
    # against whatever variables the registry knows about.
    is_complete, missing = check_completeness(fact_set, [])

    # Stage 9: route
    lane = route(
        req.company,
        req.message,
        has_verified_rule=False,  # full impl: look up from audit results
        facts_complete=is_complete,
        unverified_turn_count=_unverified_counts[session_id],
    )

    # Stage 10: execute lane
    if lane == Lane.HANDOFF:
        lane_result = run_handoff_lane(reason="escalation_triggered")
    elif lane == Lane.VERIFIED:
        # In full impl: pass the matched Finding from the audit
        lane_result = run_standard_lane()  # fallback until wired to audit
    else:
        lane_result = run_standard_lane()

    # Track unverified turns
    if lane != Lane.VERIFIED:
        _unverified_counts[session_id] += 1
    else:
        _unverified_counts[session_id] = 0

    # Stage 11: phrase response
    situation = f"Customer said: {req.message}"
    reply = phrase_response(lane_result, situation)

    # Record assistant turn
    bot_turn = ChatTurn(
        session_id=session_id,
        role="assistant",
        text=reply,
        lane=lane,
        trust_verified=lane_result.verified,
        counterexample=lane_result.counterexample,
    )
    _sessions[session_id].append(bot_turn)

    return ChatMessageResponse(
        session_id=session_id,
        reply=reply,
        lane=lane.value,
        trust_verified=lane_result.verified,
        counterexample=lane_result.counterexample,
        facts=fact_set.facts,
        missing_variables=missing,
    )


@router.get("/history/{session_id}", response_model=ChatHistoryResponse)
def get_history(session_id: str) -> ChatHistoryResponse:
    """Retrieve chat transcript for a session."""
    turns = _sessions.get(session_id)
    if turns is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")

    return ChatHistoryResponse(
        session_id=session_id,
        messages=[
            ChatHistoryMessage(
                role=t.role,
                text=t.text,
                lane=t.lane.value if t.lane else None,
                trust_verified=t.trust_verified,
                timestamp=t.timestamp,
            )
            for t in turns
        ],
    )
