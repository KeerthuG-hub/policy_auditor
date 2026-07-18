"""
src/live/extract_facts.py  —  Stage 7

Extracts structured facts from a live chat transcript using the LLM.
Same variable-name conventions as Stage 3 so the variable registry
(populated during the audit) can type-check what comes out.

Flags missing required facts rather than defaulting them.

CHANGE LOG (fix for live-chat clarify-loop bug):
  - The evidence check used to require the LLM's `raw_span` to be an
    EXACT contiguous substring of the concatenated customer text (after
    only lowercasing + stripping punctuation). Real customer messages
    have typos, and a raw_span the LLM lightly re-copies with different
    spelling/casing/word-order will fail that check even when it's
    clearly grounded in something the customer said — and it fails
    SILENTLY (just a debug log), so the fact is dropped, the required
    variable never gets filled, and Stage 8/9 re-ask the same question
    forever. This is very likely what was happening with your
    packaging/unused facts specifically.
  - `_evidence_supported` now tries three levels, in order, before
    discarding a fact:
      1. exact substring (fast path, unchanged behavior when it works)
      2. token-subset match (span's words all appear somewhere in what
         the customer said, order/adjacency independent — tolerant of
         the extractor lightly rewording)
      3. fuzzy sliding-window match against each customer turn (tolerant
         of typos in either the customer's message or the LLM's copy)
    Only if none of these hold is the fact discarded as unsupported.
"""
from __future__ import annotations

import difflib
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

# Fuzzy-match threshold for the typo-tolerant fallback. Lower = more
# permissive (risk: accepting weakly-related evidence). 0.75 tolerates a
# handful of typos in a short phrase without accepting unrelated text.
_FUZZY_THRESHOLD = 0.75


def _load_prompt() -> str:
    return (_PROMPTS_DIR / "extract_facts.txt").read_text()


def _format_transcript(turns: List[ChatTurn]) -> str:
    lines = []
    for t in turns:
        label = "Customer" if t.role == "customer" else "Assistant"
        lines.append(f"[{label}]: {t.text}")
    return "\n".join(lines)


def _normalise_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _customer_texts(turns: List[ChatTurn]) -> List[str]:
    """Individual normalised customer turns (not concatenated) — needed
    for the fuzzy sliding-window check, which operates turn-by-turn."""
    return [_normalise_text(turn.text) for turn in turns if turn.role == "customer"]


def _customer_evidence(turns: List[ChatTurn]) -> str:
    return " ".join(_customer_texts(turns))


def _fuzzy_window_match(needle: str, haystack: str, threshold: float = _FUZZY_THRESHOLD) -> bool:
    """True if some contiguous word-window of `haystack` is a close match
    (typo-tolerant) to `needle`. Tries the needle's word count and a
    couple of neighboring window sizes, since the extractor's copy and
    the customer's original phrasing won't always have identical word
    counts (e.g. "not used" vs "never used it")."""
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


def _evidence_supported(raw_span: str, customer_evidence: str, customer_turn_texts: List[str]) -> bool:
    """Decide whether `raw_span` is grounded in what the customer actually
    said. Tries progressively more permissive checks; a fact is only
    discarded if none of them succeed."""
    norm_span = _normalise_text(raw_span)
    if not norm_span:
        return False

    # 1. Exact contiguous substring — fast path, catches the common case.
    if norm_span in customer_evidence:
        return True

    # 2. Token-subset — every word in the span appears somewhere in what
    #    the customer said, regardless of order/adjacency. Tolerant of
    #    the extractor lightly rewording or reordering the span.
    span_tokens = norm_span.split()
    evidence_tokens = set(customer_evidence.split())
    if span_tokens and all(tok in evidence_tokens for tok in span_tokens):
        return True

    # 3. Fuzzy sliding-window — tolerant of typos in the customer's
    #    message or the extractor's copy of it (e.g. "packagign" vs
    #    "packaging"). Checked per-turn so a short span isn't diluted by
    #    unrelated text elsewhere in a long transcript.
    for turn_text in customer_turn_texts:
        if _fuzzy_window_match(norm_span, turn_text):
            return True

    return False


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

    # Format and inject the allowed variables list
    vars_list = [f"- {name} ({vtype})" for name, vtype in registry._types.items()]
    vars_schema = "\n".join(vars_list)

    # Prepend variables schema guidelines to prompt
    guideline = (
        "Map the customer's claims to the following list of allowed variables. "
        "Do not extract facts for variables that are not on this list. "
        "Prioritize values for the required variables below. Do not omit a clear "
        "number, date, or yes/no answer that supplies one of them.\n"
        f"REQUIRED VARIABLES: {', '.join(required_vars or []) or 'None specified'}\n\n"
        "Pay special attention to negative responses (e.g., 'no', 'none', 'only this', 'nothing else', 'i don't have anything else') "
        "to assistant's questions about a variable, and set their values to false if they represent boolean variables.\n\n"
        "When copying raw_span, copy the customer's words as literally as possible "
        "(including their spelling), rather than correcting or rephrasing them.\n\n"
        "ALLOWED VARIABLES:\n"
        f"{vars_schema}\n\n"
    )
    prompt = guideline + prompt_template.replace("{transcript}", transcript)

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
        items = []

    facts: Dict[str, Any] = {}
    raw_facts: List[Fact] = []
    customer_evidence = _customer_evidence(turns)
    customer_turn_texts = _customer_texts(turns)
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name", "")
        value = item.get("value")
        raw_span = str(item.get("raw_span", "")).strip()
        if not name:
            continue
        # A fact must be traceable to words the customer actually supplied.
        # This blocks an extractor from inventing internal workflow state.
        # See _evidence_supported for the (typo/paraphrase tolerant) checks.
        if not raw_span or not _evidence_supported(raw_span, customer_evidence, customer_turn_texts):
            logger.warning(
                "Stage 7: discarded unsupported fact '%s' (raw_span=%r not "
                "grounded in customer text even after fuzzy matching)",
                name, raw_span,
            )
            continue
        coerced = _coerce_value(value, registry, name)
        facts[name] = coerced
        raw_facts.append(Fact(name=name, value=coerced, raw_span=raw_span))

    missing = [v for v in (required_vars or []) if v not in facts]

    logger.info("Stage 7: extracted %d facts, %d missing", len(facts), len(missing))
    return FactSet(facts=facts, missing_required=missing)