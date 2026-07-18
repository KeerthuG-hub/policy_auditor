"""
src/api/chat_routes.py

POST /chat/message      — Stages 7–11
GET  /chat/history/{id} — session transcript

Full file. Includes both fixes applied so far:
  1. Safety-net wrapper: the real pipeline body lives in `_run_pipeline`;
     `send_message` is a thin try/except wrapper around it so any
     unhandled exception anywhere in Stages 7-11 degrades to a clean
     HANDOFF response instead of a 500 or a broken reply.
  2. Standard-lane reachability fix: previously `elif not
     has_verified_rule:` handed off ANY message without an exact rule
     match, even when retrieval had found clearly relevant policy text
     (context_chunks). That made run_standard_lane — the "read the
     retrieved policy text and answer from it" path — effectively dead
     code, so anything that wasn't a perfect rule match escalated
     instead of answering. Now it only hands off when there's truly
     nothing relevant retrieved either; otherwise it answers grounded
     in whatever context was found, correctly labeled unverified.

If you're replacing your existing chat_routes.py: overwrite the whole
file with this one rather than hand-merging.
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException

from src.api.models import (
    ChatHistoryMessage,
    ChatHistoryResponse,
    ChatMessageRequest,
    ChatMessageResponse,
)
from src.audit.ingest import ingest
from src.core.rule_matching import extract_variable_names
from src.core.schema import ChatTurn, FactSet, Lane, Rule
from src.core.variables import VariableRegistry
from src.live.audit_cache import find_verified_translation
from src.live.completeness import check_completeness, generate_clarifying_question, is_outcome_already_determined
from src.live.extract_facts import extract_facts
from src.live.lanes import LaneResult, run_condition_not_met_lane, run_handoff_lane, run_standard_lane, run_verified_lane
from src.live.phrasing import phrase_response
from src.live.retrieval import top_relevant_chunks
from src.live.router import route, _is_out_of_scope, _load_lane_config
from src.core.z3_engine import check_condition_with_facts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# In-memory session state
_sessions: Dict[str, List[ChatTurn]] = {}
_unverified_counts: Dict[str, int] = {}
_session_facts: Dict[str, Dict[str, object]] = {}


def _required_vars_for_rule(rule: Optional[Rule]) -> List[str]:
    if rule is None:
        return []
    return sorted(extract_variable_names(rule.condition))


def _customer_context(turns: List[ChatTurn]) -> str:
    return "\n".join(turn.text for turn in turns if turn.role == "customer")


def _merge_session_facts(session_id: str, extracted: FactSet) -> FactSet:
    facts = _session_facts.setdefault(session_id, {})
    facts.update(extracted.facts)
    return FactSet(facts=dict(facts), missing_required=extracted.missing_required)


def _safe_fallback_response(session_id: str) -> ChatMessageResponse:
    """The one guaranteed-safe reply. No LLM call, no solver call, no
    retrieval — just a static, honest message and a HANDOFF lane."""
    return ChatMessageResponse(
        session_id=session_id,
        reply=(
            "I'm having trouble processing that right now, so let me "
            "connect you with a team member who can help directly."
        ),
        lane="handoff",
        trust_verified=False,
        counterexample=None,
        facts={},
        missing_variables=[],
    )


def _run_pipeline(req: ChatMessageRequest) -> ChatMessageResponse:
    """Original Stage 7-11 body. Raises on unexpected failure; callers
    must not expose that directly to the client (see send_message)."""
    session_id = req.session_id or uuid.uuid4().hex[:12]

    if session_id not in _sessions:
        _sessions[session_id] = []
        _unverified_counts[session_id] = 0
        _session_facts[session_id] = {}

    user_turn = ChatTurn(session_id=session_id, role="customer", text=req.message)
    _sessions[session_id].append(user_turn)

    registry_path = _REPO_ROOT / "data" / req.company / "variables.json"
    registry = VariableRegistry(registry_path)

    # Choose a rule from the full customer request. A brief follow-up such
    # as "yes" must not lose the original refund/return topic.
    customer_context = _customer_context(_sessions[session_id])
    policy_version, candidate_translation = find_verified_translation(
        req.company,
        customer_context,
        list(_session_facts[session_id].keys()),
    )
    candidate_rule = candidate_translation.rule if candidate_translation else None
    required_vars = _required_vars_for_rule(candidate_rule)

    # Extract only the new answer plus the immediately preceding assistant
    # question, then merge it into durable session facts.
    recent_turns = _sessions[session_id][-2:]
    extracted = extract_facts(recent_turns, registry, required_vars=required_vars)
    fact_set = _merge_session_facts(session_id, extracted)

    # Stage 8: completeness against that rule's actual variables.
    is_complete, missing = check_completeness(
        fact_set,
        required_vars,
        variable_types=(candidate_translation.variables if candidate_translation else None),
        variable_registry=registry,
    )
    has_verified_rule = candidate_rule is not None
    condition_result: Optional[str] = None
    if candidate_translation is not None and is_complete:
        try:
            condition_result = check_condition_with_facts(
                candidate_translation.condition_expr,
                fact_set.facts,
                candidate_translation.variables,
            )
        except Exception as exc:
            logger.warning("Live condition evaluation unavailable: %s", exc)
            condition_result = "unknown"

    # Retrieve from the whole customer request so standard-lane responses
    # keep their topic even on terse follow-ups.
    policy_chunks = ingest(req.company)
    context_chunks = top_relevant_chunks(policy_chunks, customer_context, k=3)

    # Stage 9: route
    lane = route(
        req.company,
        req.message,
        has_verified_rule=has_verified_rule,
        facts_complete=is_complete,
        unverified_turn_count=_unverified_counts[session_id],
    )

    # Determine the handoff reason for the router's HANDOFF decision so
    # the right message is generated downstream.
    _oos = _is_out_of_scope(req.message)
    _lane_config = _load_lane_config().get(req.company, {})
    _handoff_keywords: list = _lane_config.get("escalation", {}).get("handoff_keywords", [])
    _handoff_keywords_hit = any(kw.lower() in req.message.lower() for kw in _handoff_keywords)

    # Stage 10: execute lane
    if lane == Lane.HANDOFF and _oos and not _handoff_keywords_hit:
        lane_result = run_handoff_lane(reason="out_of_scope")
    elif lane == Lane.HANDOFF:
        lane_result = run_handoff_lane(reason="escalation_triggered")
    elif lane == Lane.VERIFIED and candidate_rule is not None and condition_result == "sat":
        lane_result = run_verified_lane(candidate_rule, fact_set.facts)
    elif lane == Lane.VERIFIED and condition_result == "unsat":
        lane_result = run_condition_not_met_lane(candidate_rule, fact_set.facts)
    elif lane == Lane.VERIFIED and condition_result == "unknown":
        lane_result = run_handoff_lane(reason="condition_evaluation_inconclusive")
    elif has_verified_rule and not is_complete and missing and candidate_translation is not None:
        # A verified rule exists but we're missing some facts. Check
        # whether the facts we already have already settle the outcome
        # before asking another question.
        outcome_determined, outcome_met = is_outcome_already_determined(
            candidate_translation.condition_expr
            if isinstance(candidate_translation.condition_expr, str)
            else candidate_translation.condition_z3,
            fact_set.facts,
            required_vars,
        )
        if outcome_determined and outcome_met:
            lane_result = run_verified_lane(candidate_rule, fact_set.facts)
        elif outcome_determined and not outcome_met:
            lane_result = run_condition_not_met_lane(candidate_rule, fact_set.facts)
        else:
            question = generate_clarifying_question(
                missing,
                context=f"Customer conversation: {customer_context}\nKnown facts: {fact_set.facts}",
            )
            lane_result = LaneResult(lane=Lane.STANDARD, decision=question, verified=False)
    elif has_verified_rule and not is_complete and missing:
        # No candidate_translation — fall back to clarifying question.
        question = generate_clarifying_question(
            missing,
            context=f"Customer conversation: {customer_context}\nKnown facts: {fact_set.facts}",
        )
        lane_result = LaneResult(lane=Lane.STANDARD, decision=question, verified=False)
    elif not has_verified_rule and not context_chunks:
        # No matched rule AND nothing relevant retrieved either — there's
        # genuinely nothing to ground an answer in, so hand off instead
        # of guessing.
        lane_result = run_handoff_lane(reason="no_analyzable_rule_for_request")
    else:
        # No exact verified rule matched, but *some* relevant policy/bot
        # text was retrieved — answer grounded in that instead of
        # escalating every question that isn't an exact rule hit.
        lane_result = run_standard_lane(
            user_message=customer_context,
            context_chunks=context_chunks,
            facts=fact_set.facts,
        )

    # The executed lane, not the pre-routing candidate, is what the UI and
    # session bookkeeping must expose.
    lane = lane_result.lane

    # Track unverified turns (drives Stage 9's handoff escalation)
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
        policy_version=policy_version,
    )


@router.post("/message", response_model=ChatMessageResponse)
def send_message(req: ChatMessageRequest) -> ChatMessageResponse:
    """Public route. Delegates to _run_pipeline; guarantees a well-formed
    response even if that pipeline raises."""
    session_id = req.session_id or "unknown"
    try:
        return _run_pipeline(req)
    except Exception:
        logger.exception(
            "Stage 7-11 pipeline raised for session %s, company %s — "
            "falling back to HANDOFF instead of propagating.",
            session_id, req.company,
        )
        return _safe_fallback_response(session_id)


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