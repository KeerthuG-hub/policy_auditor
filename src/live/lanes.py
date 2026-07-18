"""
src/live/lanes.py  —  Stage 10

Three functions, one per lane, each independently testable:
  - run_verified_lane: Z3-backed response with counterexample/proof.
  - run_standard_lane: LLM response grounded in retrieved policy/bot
    text (Stage 10 retrieval) — NOT formally verified, but no longer a
    single canned sentence for every message.
  - run_handoff_lane: escalate to human agent.

Each returns a LaneResult dataclass that Stage 11 (phrasing) consumes.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.schema import Chunk, Lane, Rule

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"


@dataclass
class LaneResult:
    lane: Lane
    decision: str
    verified: bool = False
    rule: Optional[Rule] = None
    counterexample: Optional[Dict[str, Any]] = None
    handoff_reason: str = ""


def run_verified_lane(rule: Rule, facts: Dict[str, Any]) -> LaneResult:
    """Use an analyzable rule from the current policy version."""
    return LaneResult(
        lane=Lane.VERIFIED,
        decision=f"Based on the current policy: {rule.action}.",
        verified=True,
        rule=rule,
    )


def run_condition_not_met_lane(rule: Rule, facts: Dict[str, Any]) -> LaneResult:
    """Explain a rejected outcome using the rule's own source evidence."""
    evidence_names = list(rule.condition_evidence)
    relevant_facts = [
        f"{name.replace('_', ' ')}: {facts[name]}"
        for name in evidence_names
        if name in facts
    ]
    fact_text = f" You provided {', '.join(relevant_facts)}." if relevant_facts else ""
    policy_text = (rule.raw_text.strip() or rule.condition).rstrip(".")
    return LaneResult(
        lane=Lane.STANDARD,
        decision=(
            f"Under the current policy: {policy_text}.{fact_text} "
            "Based on the information provided, the conditions for this outcome are not met."
        ),
        verified=True,
        rule=rule,
    )


def run_standard_lane(
    user_message: str = "",
    context_chunks: Optional[List[Chunk]] = None,
    facts: Optional[Dict[str, Any]] = None,
) -> LaneResult:
    """
    Standard lane: LLM phrasing grounded in retrieved policy/bot chunks.
    Explicitly NOT Z3-verified — TrustBadge/LaneIndicator downstream must
    keep showing that distinction — but it now actually reads the
    customer's message and the relevant policy text instead of returning
    one hardcoded sentence for every question.
    """
    from src.llm.client import call_llm

    context_chunks = context_chunks or []
    facts = facts or {}
    context = "\n\n".join(f"[{c.heading}]\n{c.text}" for c in context_chunks) or "No relevant policy text found."
    facts_text = ", ".join(f"{k}={v}" for k, v in facts.items()) or "None known yet."

    prompt_template = (_PROMPTS_DIR / "standard_response.txt").read_text()
    prompt = (
        prompt_template
        .replace("{context}", context)
        .replace("{facts}", facts_text)
        .replace("{message}", user_message or "")
    )

    try:
        reply = call_llm(
            system="You are a helpful, honest customer support assistant.",
            user=prompt,
            stage="standard_response",
        ).strip()
        if not reply:
            raise ValueError("empty LLM response")
    except Exception as exc:
        logger.warning("Stage 10: standard-lane LLM call failed (%s), using fallback.", exc)
        reply = (
            "I can help with that, though I don't have enough verified policy "
            "detail to give you a fully confirmed answer right now — "
            "let me connect you with someone who can double-check."
        )

    return LaneResult(
        lane=Lane.STANDARD,
        decision=reply,
        verified=False,
    )


def run_handoff_lane(
    reason: str = "escalation_triggered",
) -> LaneResult:
    """
    Handoff lane: transfer to human agent.
    """
    logger.info("Stage 10: HANDOFF — %s", reason)
    if reason == "no_analyzable_rule_for_request":
        decision = (
            "I couldn't find a policy rule that directly covers this request, "
            "so I can't give you a policy-grounded answer. Let me connect you "
            "with a team member who can help."
        )
    elif reason == "out_of_scope":
        decision = (
            "I'm sorry, that falls outside the scope of what I'm authorised to address. "
            "I can help with returns, refunds, shipping, discounts, and other policy matters. "
            "If you have a question in those areas, I'm here to help — otherwise I can "
            "connect you with the appropriate team."
        )
    else:
        decision = "Let me connect you with a team member who can help you further."
    return LaneResult(
        lane=Lane.HANDOFF,
        decision=decision,
        verified=False,
        handoff_reason=reason,
    )
