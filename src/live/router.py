"""
src/live/router.py  —  Stage 9

Hardcoded structural logic only: determines which lane a response goes to.
Per-company escalation tweaks come from config/lanes.yaml, never from
editing this file. No LLM here.

Decision logic (in priority order):
1. Handoff keyword in user message → HANDOFF
2. Unverified turn count exceeds per-company max → HANDOFF
3. Verified rule exists with all facts present → VERIFIED
4. Otherwise → STANDARD
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List

import yaml

from src.core.schema import Lane

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "lanes.yaml"
_lanes_cache: Dict[str, Dict[str, Any]] | None = None


def _load_lane_config() -> Dict[str, Dict[str, Any]]:
    global _lanes_cache
    if _lanes_cache is not None:
        return _lanes_cache
    if _CONFIG_PATH.exists():
        _lanes_cache = yaml.safe_load(_CONFIG_PATH.read_text()) or {}
    else:
        _lanes_cache = {}
    return _lanes_cache


def route(
    company: str,
    user_message: str,
    *,
    has_verified_rule: bool = False,
    facts_complete: bool = False,
    unverified_turn_count: int = 0,
) -> Lane:
    """
    Stage 9: determine response lane.

    Args:
        company: company name for config lookup.
        user_message: latest user message text.
        has_verified_rule: a rule with TranslationStatus.OK exists for this topic.
        facts_complete: all required facts are present.
        unverified_turn_count: consecutive turns without a verified response.

    Returns:
        Lane enum value.
    """
    config = _load_lane_config().get(company, {})
    escalation = config.get("escalation", {})

    # 1. Handoff keywords
    handoff_keywords: List[str] = escalation.get("handoff_keywords", [])
    msg_lower = user_message.lower()
    for kw in handoff_keywords:
        if kw.lower() in msg_lower:
            logger.info("Stage 9: HANDOFF triggered by keyword '%s'", kw)
            return Lane.HANDOFF

    # 2. Unverified turn limit
    max_unverified = escalation.get("max_unverified_turns", 3)
    if unverified_turn_count >= max_unverified:
        logger.info(
            "Stage 9: HANDOFF triggered — %d unverified turns (max %d)",
            unverified_turn_count, max_unverified,
        )
        return Lane.HANDOFF

    # 3. Verified path
    if has_verified_rule and facts_complete:
        logger.info("Stage 9: VERIFIED lane")
        return Lane.VERIFIED

    # 4. Default
    logger.info("Stage 9: STANDARD lane")
    return Lane.STANDARD
