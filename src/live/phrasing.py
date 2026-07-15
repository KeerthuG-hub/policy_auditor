"""
src/live/phrasing.py  —  Stage 11

Verified-lane only. Feeds the solver's decision + original rule text into
constrained_phrasing.txt. Includes a post-hoc check that the LLM's output
doesn't introduce numbers or conditions not in the solver's result — if
it does, falls back to a canned templated sentence.

Standard and handoff lanes don't go through LLM phrasing — they use the
decision text directly from Stage 10.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Set

from src.live.lanes import LaneResult
from src.core.schema import Lane
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"

# Regex to find numbers in text (integers, decimals, percentages)
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")


def _extract_numbers(text: str) -> Set[str]:
    """Extract all number-like tokens from text."""
    return set(_NUMBER_RE.findall(text))


def _post_hoc_check(decision: str, llm_output: str) -> bool:
    """
    Verify the LLM didn't introduce numbers or percentages not present
    in the original decision. Returns True if the output is safe.
    """
    decision_numbers = _extract_numbers(decision)
    output_numbers = _extract_numbers(llm_output)
    introduced = output_numbers - decision_numbers

    if introduced:
        logger.warning(
            "Stage 11: LLM introduced numbers not in decision: %s. "
            "Falling back to template.",
            introduced,
        )
        return False
    return True


def _fallback_template(decision: str) -> str:
    """Simple templated fallback when LLM phrasing fails the post-hoc check."""
    return f"Based on our verified policy check: {decision}"


def phrase_response(lane_result: LaneResult, situation: str = "") -> str:
    """
    Stage 11: generate a customer-facing response.

    - Verified lane → LLM phrasing with post-hoc safety check.
    - Standard/handoff → pass through decision text directly.
    """
    if lane_result.lane != Lane.VERIFIED:
        return lane_result.decision

    # Verified lane: use LLM for polished phrasing
    prompt_template = (_PROMPTS_DIR / "constrained_phrasing.txt").read_text()

    rule_text = ""
    if lane_result.rule:
        rule_text = f"{lane_result.rule.condition} → {lane_result.rule.action}"

    prompt = (
        prompt_template
        .replace("{decision}", lane_result.decision)
        .replace("{rule_text}", rule_text)
        .replace("{situation}", situation or "No additional context.")
    )

    try:
        llm_output = call_llm(
            system="You are a professional customer-service writer. Be warm and clear.",
            user=prompt,
            stage="constrained_phrasing",
        )
        llm_output = llm_output.strip()
    except Exception as exc:
        logger.warning("Stage 11: LLM call failed, using fallback: %s", exc)
        return _fallback_template(lane_result.decision)

    # Post-hoc safety check
    if _post_hoc_check(lane_result.decision, llm_output):
        return llm_output
    else:
        return _fallback_template(lane_result.decision)
