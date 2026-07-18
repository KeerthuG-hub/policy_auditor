"""
src/live/router.py  —  Stage 9 (semantic scope-detection patch)

Replaces the keyword-list-only out-of-scope fallback with a real LLM
judgment call for the ambiguous case, instead of guessing via a retrieval-
score threshold that has to be hand-tuned per scoring scheme.

Design note: the deterministic pieces of Stage 9 (handoff keywords, turn-
count escalation, verified-lane gating) stay untouched and un-LLM'd on
purpose — those need to be reproducible and fast. Scope detection is
different: it's inherently a judgment call about meaning, not structure,
so it's a better fit for the same "LLM disambiguates among structurally-
plausible options" pattern your audit_cache.py already uses in
_select_by_meaning for rule selection. This mirrors that pattern rather
than inventing a new one.

Cost/latency note: this only calls the LLM when BOTH keyword lists are
silent (the genuinely ambiguous case) AND no candidate rule matched.
Any message with a policy keyword, or a matched rule, or a handoff
keyword, resolves without an LLM call — same as before. In practice this
should fire on a small minority of turns.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.core.schema import Lane
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "lanes.yaml"
_lanes_cache: Dict[str, Dict[str, Any]] | None = None

_POLICY_TOPIC_KEYWORDS = {
    "return", "returns", "returning", "refund", "refunds", "refunded",
    "exchange", "exchanges", "exchanged",
    "ship", "ships", "shipped", "shipping", "delivery", "deliver", "delivered",
    "tracking", "track", "order", "orders", "purchase", "purchased", "bought",
    "buy", "item", "items", "product", "products", "package", "packages",
    "discount", "discounts", "promo", "promotion", "promotions", "code", "codes",
    "coupon", "coupons", "voucher", "vouchers", "sale", "clearance",
    "cancel", "cancellation", "cancellations", "cancelled", "rebook", "rebooking",
    "luggage", "baggage", "bag", "bags", "flight", "flights", "travel",
    "booking", "reservation", "loyalty", "reward", "rewards", "membership",
    "credit", "credits", "payment", "pay", "paid", "charge", "charged",
    "account", "privacy", "data", "information", "policy", "policies",
    "warranty", "warrantied", "defective", "defect", "broken", "damaged",
    "faulty", "fault", "replace", "replacement", "supervisor",
    "agent", "support", "help", "assist", "service", "customer",
    "fee", "fees", "cost", "costs", "price", "pricing",
    "invoice", "receipt", "bill", "billing",
}

_OUT_OF_SCOPE_SIGNALS = {
    "weather", "temperature", "forecast", "rain", "sunny", "cloudy",
    "recipe", "cook", "cooking", "food", "restaurant",
    "joke", "jokes", "funny", "laugh", "meme",
    "poem", "poetry", "story", "write", "compose",
    "stock", "stocks", "crypto", "bitcoin", "invest", "investment",
    "sports", "game", "games", "score", "team",
    "movie", "film", "music", "song", "artist",
    "translate", "translation",
    "medical", "medicine", "doctor", "health", "symptom",
    "math", "calculate", "equation",
    "code", "programming", "python", "javascript",
    "recommend", "suggestion", "suggest", "advice",
}

_TOKEN_RE_ROUTER = re.compile(r"[a-z]+")


def _keyword_scope_signal(message: str) -> Optional[bool]:
    """Return True (in scope), False (out of scope), or None (ambiguous —
    no keyword-based signal either way, defer to the semantic check)."""
    tokens = set(_TOKEN_RE_ROUTER.findall(message.lower()))
    if tokens & _POLICY_TOPIC_KEYWORDS:
        return True
    if tokens & _OUT_OF_SCOPE_SIGNALS:
        return False
    return None


def _semantic_scope_check(message: str, company: str) -> bool:
    """LLM judgment call for the genuinely ambiguous case: does this
    message plausibly relate to customer-service policy (returns,
    refunds, shipping, discounts, billing, account, complaints, etc.),
    even if it doesn't contain one of our enumerated keywords?

    Returns True if OUT OF SCOPE. Fails safe: if the LLM call itself
    errors, treat as in-scope (let it through to STANDARD) rather than
    escalating on an infrastructure failure.
    """
    prompt = (
        "A customer support chatbot for a company handles topics like: "
        "returns, refunds, exchanges, shipping, discounts, promotions, "
        "billing, payments, account issues, complaints, and general "
        "customer service. Decide if the following customer message is "
        "plausibly related to ANY of those topics, even if phrased "
        "unusually or vaguely. Answer conservatively: if there's any "
        "reasonable reading where it relates to customer service, "
        "say it is in scope.\n\n"
        f"Message: {message!r}\n\n"
        'Output ONLY JSON: {"in_scope": true} or {"in_scope": false}. '
        "No explanation."
    )
    try:
        raw = call_llm(
            system="You are a precise scope classifier for a customer support system. Output only valid JSON.",
            user=prompt,
            stage="scope_check",
            cache_identity=f"scope_check_v1|{company}|{message}",
        )
        parsed = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
        in_scope = bool(parsed.get("in_scope", True))
        logger.info("Stage 9: semantic scope check for %r -> in_scope=%s", message, in_scope)
        return not in_scope
    except Exception as exc:
        logger.warning(
            "Stage 9: semantic scope check failed (%s) — defaulting to in-scope "
            "rather than escalating on an infra error.", exc,
        )
        return False


def _is_out_of_scope(
    message: str,
    *,
    has_candidate_rule: bool = False,
    company: str = "",
) -> bool:
    """
    Three-tier decision:
      1. Keyword lists (fast, cheap, deterministic) — resolves the
         overwhelming majority of messages with zero LLM calls.
      2. A matched candidate rule — strong in-scope signal, no LLM call
         needed.
      3. Only if both of those are silent: one LLM call to judge scope
         semantically, replacing the old retrieval-score-threshold guess.
    """
    keyword_signal = _keyword_scope_signal(message)
    if keyword_signal is True:
        return False
    if keyword_signal is False:
        return True

    if has_candidate_rule:
        return False

    return _semantic_scope_check(message, company)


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
    """Stage 9: determine response lane."""
    config = _load_lane_config().get(company, {})
    escalation = config.get("escalation", {})

    logger.info("Stage 9: escalation config for %s: %s", company, escalation)

    handoff_keywords: List[str] = escalation.get("handoff_keywords", [])
    msg_lower = user_message.lower()
    for kw in handoff_keywords:
        if kw.lower() in msg_lower:
            logger.info("Stage 9: HANDOFF triggered by keyword '%s'", kw)
            return Lane.HANDOFF

    if _is_out_of_scope(user_message, has_candidate_rule=has_verified_rule, company=company):
        logger.info("Stage 9: HANDOFF triggered — message is out of scope")
        return Lane.HANDOFF

    max_unverified = escalation.get("max_unverified_turns", 3)
    if unverified_turn_count >= max_unverified:
        logger.info(
            "Stage 9: HANDOFF triggered — %d unverified turns (max %d)",
            unverified_turn_count, max_unverified,
        )
        return Lane.HANDOFF

    if has_verified_rule and facts_complete:
        logger.info("Stage 9: VERIFIED lane")
        return Lane.VERIFIED

    logger.info("Stage 9: STANDARD lane")
    return Lane.STANDARD