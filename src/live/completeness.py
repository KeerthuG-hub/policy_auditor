"""
src/live/completeness.py  —  Stage 8

Diffs required variables (from the matched verified rule) against
extracted facts. No LLM needed for the diff itself; only the
clarifying-question phrasing calls the LLM (clarify_question.txt).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List

from src.core.schema import FactSet
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"


def check_completeness(
    fact_set: FactSet,
    required_variables: List[str],
) -> tuple[bool, List[str]]:
    """
    Stage 8 (part 1): check if all required variables are present.

    Returns:
        (is_complete, list_of_missing_variable_names)
    """
    missing = [v for v in required_variables if v not in fact_set.facts]
    is_complete = len(missing) == 0

    if missing:
        logger.info("Stage 8: missing variables: %s", missing)
    else:
        logger.info("Stage 8: all %d required variables present ✓", len(required_variables))

    return is_complete, missing


def generate_clarifying_question(
    missing_variables: List[str],
    context: str = "",
) -> str:
    """
    Stage 8 (part 2): generate a natural clarifying question via LLM.

    Only called when check_completeness returns missing variables.
    """
    prompt_template = (_PROMPTS_DIR / "clarify_question.txt").read_text()
    vars_text = ", ".join(missing_variables[:5])
    prompt = (
        prompt_template
        .replace("{missing_variables}", vars_text)
        .replace("{context}", context or "No prior context.")
    )

    question = call_llm(
        system="You are a friendly, professional customer service assistant.",
        user=prompt,
        stage="clarify_question",
    )
    return question.strip()
