"""Analyzable rules from the current policy version for live chat.
"""
from __future__ import annotations

import threading
import re
import json
from pathlib import Path
from typing import Dict, List, Optional

from src.audit.extract_rules import extract_rules
from src.audit.ingest import ingest, load_versions
from src.audit.translate_z3 import translate_rules
from src.core.rule_matching import extract_variable_names
from src.core.schema import Rule, TranslatedRule, TranslationStatus
from src.core.variables import VariableRegistry
from src.llm.client import call_llm

_ROOT = Path(__file__).resolve().parent.parent.parent
_lock = threading.Lock()
_cache: Dict[str, tuple[str, List[TranslatedRule]]] = {}
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_QUERY_STOPWORDS = {
    "about", "after", "before", "been", "could", "does", "from", "have",
    "item", "items", "like", "more", "need", "please", "that", "the",
    "this", "what", "when", "which", "with", "would", "your",
}

# Cap on how many rules get sent to the LLM meaning-selector per turn.
# Keeps prompt size/cost bounded even for large policies; in practice
# only a handful of rules ever clear the overlap>=2 relevance bar for a
# single customer message/context anyway.
_MAX_MEANING_CANDIDATES = 8


def _meaningful_tokens(text: str) -> set[str]:
    return {
        token for token in _TOKEN_RE.findall(text.lower())
        if len(token) > 3 and token not in _QUERY_STOPWORDS
    }


def get_current_rules(company: str) -> tuple[str, List[TranslatedRule]]:
    version = load_versions(company)["current"]
    cached = _cache.get(company)
    if cached and cached[0] == version:
        return cached
    with _lock:
        cached = _cache.get(company)
        if cached and cached[0] == version:
            return cached
        registry = VariableRegistry(_ROOT / "data" / company / "variables.json")
        translated = translate_rules(extract_rules(ingest(company), registry=registry), company, registry)
        result = (
            version,
            [
                item for item in translated
                if item.status == TranslationStatus.OK
                and (not extract_variable_names(item.rule.condition) or item.rule.condition_evidence)
            ],
        )
        _cache[company] = result
        return result


def invalidate(company: str) -> None:
    with _lock:
        _cache.pop(company, None)


def _parse_selected_rule_id(raw: str, candidates: List[TranslatedRule]) -> Optional[str]:
    """Accept only a selector response that names one offered rule ID."""
    try:
        selected = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
    except json.JSONDecodeError:
        return None
    rule_id = selected.get("rule_id") if isinstance(selected, dict) else None
    valid_ids = {item.rule.id for item in candidates}
    return rule_id if isinstance(rule_id, str) and rule_id in valid_ids else None


def _select_by_meaning(candidates: List[TranslatedRule], customer_context: str) -> Optional[TranslatedRule]:
    """Select only among already evidenced and compiled candidate rules.

    Safe to short-circuit on a single candidate ONLY because callers now
    pass every rule that cleared the relevance bar (not just those tied
    for the top raw score) — see find_verified_translation changelog.
    """
    if len(candidates) == 1:
        return candidates[0]
    choices = [
        {"id": item.rule.id, "policy_text": item.rule.raw_text, "condition": item.rule.condition, "action": item.rule.action}
        for item in candidates
    ]
    prompt = (
        "Choose the single policy rule that directly determines the customer's requested outcome. "
        "Use the policy text and condition, not generic word overlap. Prefer the rule that establishes "
        "eligibility, permission, obligation, or prohibition over a rule describing administrative processing. "
        "If no single rule directly applies, return {\"rule_id\": null}.\n\n"
        f"Customer conversation:\n{customer_context}\n\nCandidate rules:\n{json.dumps(choices)}\n\n"
        "Output only JSON: {\"rule_id\": \"one offered id\"} or {\"rule_id\": null}."
    )
    try:
        raw = call_llm(
            system="You are a precise policy-rule selector. Output only valid JSON.",
            user=prompt,
            stage="select_live_rule",
            cache_identity=f"select_live_rule_v1|{customer_context}|{json.dumps(choices, sort_keys=True)}",
        )
    except Exception:
        return None
    selected_id = _parse_selected_rule_id(raw, candidates)
    return next((item for item in candidates if item.rule.id == selected_id), None)


def find_verified_translation(company: str, user_message: str, fact_names: List[str]) -> tuple[str, Optional[TranslatedRule]]:
    version, translated = get_current_rules(company)
    message_tokens = _meaningful_tokens(user_message)
    scored: list[tuple[int, TranslatedRule]] = []
    for item in translated:
        rule = item.rule
        rule_tokens = _meaningful_tokens(f"{rule.raw_text} {rule.condition} {rule.action}")
        overlap = message_tokens & rule_tokens
        # A single generic word must not turn an unrelated question into a
        # policy match. Facts refine an already-matched topic; they do not
        # select one.
        if len(overlap) >= 2:
            score = len(overlap)
            scored.append((score, item))
    if not scored:
        return version, None

    # Let meaning-based selection choose among every rule that cleared the
    # relevance bar, not just whichever happened to have the single
    # highest raw keyword-overlap count. Raw overlap is a weak proxy for
    # relevance: an administrative/processing rule can easily out-score
    # the true eligibility rule just by sharing more common words (see
    # changelog above), and that must not be enough to win outright
    # without the LLM's meaning check ever running.
    seen_ids: set[str] = set()
    candidates: List[TranslatedRule] = []
    for _, item in sorted(scored, key=lambda pair: -pair[0]):
        if item.rule.id not in seen_ids:
            seen_ids.add(item.rule.id)
            candidates.append(item)
        if len(candidates) >= _MAX_MEANING_CANDIDATES:
            break

    return version, _select_by_meaning(candidates, user_message)


def find_verified_rule(company: str, user_message: str, fact_names: List[str]) -> tuple[str, Optional[Rule]]:
    """Backward-compatible rule-only lookup."""
    version, translated = find_verified_translation(company, user_message, fact_names)
    return version, translated.rule if translated else None