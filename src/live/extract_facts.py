"""
src/live/extract_facts.py  —  Stage 7

Extracts structured facts from a live chat transcript using the LLM.
Same variable-name conventions as Stage 3 so the variable registry
(populated during the audit) can type-check what comes out.

Flags missing required facts rather than defaulting them.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List

from src.core.schema import ChatTurn, Fact, FactSet
from src.core.variables import VariableRegistry
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"


def _load_prompt() -> str:
    return (_PROMPTS_DIR / "extract_facts.txt").read_text()


def _format_transcript(turns: List[ChatTurn]) -> str:
    lines = []
    for t in turns:
        label = "Customer" if t.role == "customer" else "Assistant"
        lines.append(f"[{label}]: {t.text}")
    return "\n".join(lines)


def _clean_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return text


def _coerce_value(val: Any, registry: VariableRegistry, name: str) -> Any:
    """Coerce a value to the type the registry knows about, if possible."""
    known_type = registry.get(name)
    if known_type == "Bool":
        if isinstance(val, str):
            return val.lower() in ("true", "yes", "1")
        return bool(val)
    if known_type in ("Int", "Real"):
        try:
            return int(val) if known_type == "Int" else float(val)
        except (ValueError, TypeError):
            return val
    return val


def extract_facts(
    turns: List[ChatTurn],
    registry: VariableRegistry,
    required_vars: List[str] | None = None,
) -> FactSet:
    """
    Stage 7: extract facts from chat transcript.

    Args:
        turns: conversation so far.
        registry: VariableRegistry (from Stage 3 audit run).
        required_vars: if known, list of variables needed for verification.

    Returns:
        FactSet with extracted facts and any missing required vars.
    """
    if not turns:
        return FactSet(missing_required=required_vars or [])

    transcript = _format_transcript(turns)
    prompt_template = _load_prompt()
    prompt = prompt_template.replace("{transcript}", transcript)

    raw = call_llm(
        system="You are a precise information extractor. Output only valid JSON.",
        user=prompt,
        stage="extract_facts",
    )

    cleaned = _clean_json(raw)
    try:
        items = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning("Stage 7: JSON parse failed: %s\nRaw: %s", exc, raw[:300])
        return FactSet(missing_required=required_vars or [])

    facts: Dict[str, Any] = {}
    raw_facts: List[Fact] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name", "")
        value = item.get("value")
        if not name:
            continue
        coerced = _coerce_value(value, registry, name)
        facts[name] = coerced
        raw_facts.append(Fact(name=name, value=coerced, raw_span=item.get("raw_span")))

    missing = [v for v in (required_vars or []) if v not in facts]

    logger.info("Stage 7: extracted %d facts, %d missing", len(facts), len(missing))
    return FactSet(facts=facts, missing_required=missing)
