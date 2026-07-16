"""
src/audit/extract_rules.py  —  Stage 2

Takes Chunks from Stage 1, sends each to the LLM with the extract_rules
prompt, parses the JSON response into Rule objects. Contains zero domain
vocabulary — the prompt says "extract atomic, checkable rules," full stop.

On parse failure: logs the bad JSON, skips that chunk, continues. Never
crashes the pipeline for one bad LLM response.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import List, Optional, Any

from src.core.schema import Chunk, Rule, Source
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"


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


def _parse_rules_json(raw: str, source: Source, chunk_heading: str) -> List[Rule]:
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
        rules.append(Rule(
            id=f"{source.value}_{rule_id}",
            source=source,
            raw_text=item.get("raw_text", ""),
            condition=condition,
            action=action,
            topic_hint=item.get("topic_hint"),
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
            cache_identity=f"extract_rules|{chunk.source.value}|{chunk.heading}|{chunk.text}",
        )
        rules = _parse_rules_json(raw, chunk.source, chunk.heading)
        logger.info(
            "Stage 2: chunk '%s' (%s) → %d rules",
            chunk.heading, chunk.source.value, len(rules),
        )
        all_rules.extend(rules)

    # Stable ordering: policy rules first, then bot, each in extraction order.
    policy_rules = [r for r in all_rules if r.source == Source.POLICY]
    bot_rules = [r for r in all_rules if r.source == Source.BOT]
    return policy_rules + bot_rules
