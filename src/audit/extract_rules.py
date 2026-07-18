"""
src/audit/extract_rules.py 

On parse failure: logs the bad JSON, skips that chunk, continues. Never
crashes the pipeline for one bad LLM response.

"""
from __future__ import annotations

import difflib
import json
import logging
import re
from pathlib import Path
from typing import List, Optional, Any

from src.core.schema import Chunk, Rule, Source
from src.core.rule_matching import extract_variable_names
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_FUZZY_THRESHOLD = 0.8


def _load_prompt() -> str:
    return (_PROMPTS_DIR / "extract_rules.txt").read_text()


def _clean_json(text: str) -> str:
    """Strip markdown fences and leading/trailing noise from LLM output."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    # Sometimes the LLM wraps in extra text before/after the array.
    # Find the outermost [ ... ] and extract it.
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return text


def _normalise_evidence(text: str) -> str:
    """Token-normalised text: lowercased, punctuation stripped, whitespace
    collapsed. Punctuation differences between raw_text and a condition
    evidence span (hyphens, quotes, trailing periods, etc.) must not by
    themselves cause a legitimate evidence span to be rejected."""
    return " ".join(_TOKEN_RE.findall(text.lower()))


def _fuzzy_window_match(needle: str, haystack: str, threshold: float = _FUZZY_THRESHOLD) -> bool:
    """True if some contiguous word-window of `haystack` closely matches
    `needle` (typo/rewording tolerant). Tries the needle's word count and
    a couple of neighboring window sizes."""
    needle_tokens = needle.split()
    hay_tokens = haystack.split()
    n = len(needle_tokens)
    if n == 0 or not hay_tokens:
        return False
    for window_len in {n, n + 1, n - 1, n + 2}:
        if window_len <= 0:
            continue
        for i in range(max(0, len(hay_tokens) - window_len + 1)):
            window = " ".join(hay_tokens[i:i + window_len])
            if difflib.SequenceMatcher(None, needle, window).ratio() >= threshold:
                return True
    return False


def _evidence_grounded(span: str, raw_text: str) -> bool:
    """Is `span` grounded in `raw_text`? Tries progressively more
    permissive checks; only fails if none of them hold. See changelog."""
    norm_span = _normalise_evidence(span)
    norm_raw = _normalise_evidence(raw_text)
    if not norm_span:
        return False

    # 1. Exact substring on token-normalised text.
    if norm_span in norm_raw:
        return True

    # 2. Token-subset — every word in the span appears somewhere in
    #    raw_text, regardless of order/adjacency.
    span_tokens = norm_span.split()
    raw_tokens = set(norm_raw.split())
    if span_tokens and all(tok in raw_tokens for tok in span_tokens):
        return True

    # 3. Fuzzy sliding-window — tolerant of minor rewording/typos.
    return _fuzzy_window_match(norm_span, norm_raw)


def _parse_rules_json(raw: str, source: Source, chunk_heading: str, version_id: str | None = None) -> List[Rule]:
    """Parse the LLM JSON response into Rule objects."""
    cleaned = _clean_json(raw)
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning(
            "Stage 2: JSON parse failed for chunk '%s': %s\nRaw (first 300 chars): %s",
            chunk_heading, exc, raw[:300],
        )
        return []

    if not isinstance(items, list):
        logger.warning("Stage 2: Expected JSON array, got %s for chunk '%s'", type(items).__name__, chunk_heading)
        return []

    rules: List[Rule] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rule_id = item.get("id", f"rule_{len(rules)}")
        condition = item.get("condition", "")
        action = item.get("action", "")
        if not condition and not action:
            continue
        raw_text = str(item.get("raw_text", "")).strip()
        evidence = item.get("condition_evidence", {})
        if not isinstance(evidence, dict):
            evidence = {}
        condition_vars = extract_variable_names(str(condition))
        validated_evidence = {
            str(name): str(span).strip()
            for name, span in evidence.items()
            if str(name) in condition_vars
            and str(span).strip()
            and _evidence_grounded(str(span), raw_text)
        }
        unsupported = condition_vars - set(validated_evidence)
        # A rule used in live chat must justify each customer-input variable
        # from its own extracted source sentence. Keep non-evidenced rules
        # out of the live path rather than asking customers invented questions.
        if condition_vars and unsupported:
            logger.warning(
                "Skipping rule '%s': incomplete condition evidence (unsupported: %s)",
                rule_id, sorted(unsupported),
            )
            continue
        rules.append(Rule(
            id=f"{version_id}:{rule_id}" if version_id else rule_id,
            source=source,
            raw_text=raw_text,
            condition=condition,
            action=action,
            topic_hint=item.get("topic_hint"),
            version_id=version_id,
            condition_evidence=validated_evidence,
        ))
    return rules


def extract_rules(chunks: List[Chunk], registry: Optional[Any] = None) -> List[Rule]:
    """
    Stage 2: extract atomic rules from chunks via LLM.

    Each chunk is sent independently (not batched) so the prompt stays
    focused and the cache is granular — re-running after editing one
    section of the policy only re-calls the LLM for the changed chunk.

    Returns all extracted Rule objects, policy-sourced first.
    """
    prompt_template = _load_prompt()
    if registry and hasattr(registry, "_types") and registry._types:
        vocab = ", ".join(sorted(registry._types.keys()))
        prompt_template += f"\n\nIMPORTANT: Use the following standard variables whenever possible. Only invent new ones if none of these fit:\n{vocab}"

    all_rules: List[Rule] = []

    for chunk in chunks:
        prompt = prompt_template.replace("{text}", chunk.text)
        raw = call_llm(
            system="You are a precise policy rule extractor. Output only valid JSON.",
            user=prompt,
            stage="extract_rules",
                cache_identity=f"extract_rules_v2|{chunk.source.value}|{chunk.heading}|{chunk.text}",
        )
        rules = _parse_rules_json(raw, chunk.source, chunk.heading, chunk.version_id)
        logger.info(
            "Stage 2: chunk '%s' (%s) → %d rules",
            chunk.heading, chunk.source.value, len(rules),
        )
        all_rules.extend(rules)

    return all_rules