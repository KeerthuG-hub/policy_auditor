"""
src/live/completeness.py  —  Stage 8

Diffs required variables (from the matched verified rule) against
extracted facts. No LLM needed for the diff itself; only the
clarifying-question phrasing calls the LLM (clarify_question.txt).

CHANGE LOG (fix for live-chat clarify-loop bug):
  - check_completeness now accepts an optional `variable_registry` +
    `variable_types` so it can tell the difference between:
      (a) a variable that's simply not in fact_set.facts yet -> keep
          asking, this is genuinely "missing"
      (b) a variable whose declared type the solver can never use
          (currently only "Str") -> NOT worth blocking on; the caller
          should proceed to the solver check with what it has, rather
          than looping forever waiting for a fact that will never make
          check_completeness meaningfully "more complete".
    Previously, presence alone marked a variable complete, even when its
    type made it useless to the solver (see z3_engine.py fix) — so the
    orchestrator would think it had everything it needed, call the
    solver, get back "unknown", and (with no other signal available)
    loop back into asking for the same "missing" variable again.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.schema import FactSet
from src.core.variables import VariableRegistry
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"


def check_completeness(
    fact_set: FactSet,
    required_variables: List[str],
    variable_types: Optional[Dict[str, str]] = None,
    variable_registry: Optional[VariableRegistry] = None,
) -> tuple[bool, List[str]]:
    """
    Stage 8 (part 1): check if all required variables are present AND
    usable by the solver.

    `variable_types` (name -> declared type, e.g. from
    TranslatedRule.variables) or `variable_registry` should be supplied so
    this function can exclude solver-unresolvable variables (Str) from
    what it demands. If neither is supplied, behavior falls back to a
    presence-only check (legacy behavior) — callers are strongly
    encouraged to pass one of these to avoid the false-completeness bug.

    Returns:
        (is_complete, list_of_missing_variable_names)

    Note: `is_complete=True` here means "ready to hand to the solver",
    not "every requested variable has a value" — solver-unresolvable
    variables are dropped from the requirement rather than counted as
    missing, since no amount of asking will make them resolvable.
    """
    def _is_resolvable(name: str) -> bool:
        if variable_registry is not None:
            return variable_registry.is_solver_resolvable(name)
        if variable_types is not None:
            from src.core.z3_engine import variable_is_solver_resolvable
            return variable_is_solver_resolvable(variable_types.get(name))
        # No type information supplied — can't tell, assume resolvable
        # (preserves old presence-only behavior when callers haven't been
        # updated yet).
        return True

    effective_required = [v for v in required_variables if _is_resolvable(v)]
    skipped = [v for v in required_variables if v not in effective_required]
    if skipped:
        logger.info(
            "Stage 8: excluding solver-unresolvable variables from "
            "completeness requirement: %s", skipped,
        )

    missing = [v for v in effective_required if v not in fact_set.facts]
    is_complete = len(missing) == 0

    if missing:
        logger.info("Stage 8: missing variables: %s", missing)
    else:
        logger.info("Stage 8: all %d resolvable required variables present ✓", len(effective_required))

    return is_complete, missing


def _try_eval_simple_condition(condition: str, facts: Dict) -> Optional[bool]:
    """
    Attempt to evaluate simple numeric/boolean comparisons in a condition
    string against known facts, WITHOUT the Z3 engine.

    Handles patterns like:
      days_since_purchase <= 14
      days_since_purchase > 30
      item_defective == True
      item_used == False

    Returns True/False if the condition can be partially evaluated,
    or None if the condition is too complex for this simple evaluator.

    Only evaluates conditions where ALL referenced variables are present
    in facts — does not guess or assume defaults.
    """
    import re

    # Match "variable op value" patterns
    COMPARISON_RE = re.compile(
        r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*(<=|>=|==|!=|<|>)\s*([A-Za-z0-9_.]+)\b"
    )

    comparisons = COMPARISON_RE.findall(condition)
    if not comparisons:
        return None

    results = []
    for var, op, literal in comparisons:
        if var not in facts:
            return None  # Can't evaluate without the fact
        fact_val = facts[var]
        # Parse literal
        try:
            if literal.lower() in ("true", "false"):
                rhs: Any = literal.lower() == "true"
            elif "." in literal:
                rhs = float(literal)
            else:
                rhs = int(literal)
        except ValueError:
            return None

        # Coerce fact value for comparison
        try:
            if isinstance(rhs, bool):
                lhs: Any = bool(fact_val) if not isinstance(fact_val, bool) else fact_val
            elif isinstance(rhs, float):
                lhs = float(fact_val)
            else:
                lhs = int(fact_val)
        except (ValueError, TypeError):
            return None

        OPS = {
            "<=": lambda a, b: a <= b,
            ">=": lambda a, b: a >= b,
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
            "<": lambda a, b: a < b,
            ">": lambda a, b: a > b,
        }
        results.append(OPS[op](lhs, rhs))

    if not results:
        return None

    # If the condition uses AND logic (multiple clauses), all must hold.
    # If we can evaluate ALL clauses, return their conjunction.
    return all(results)


def is_outcome_already_determined(
    candidate_condition: str,
    facts: Dict,
    required_variables: List[str],
) -> tuple[bool, Optional[bool]]:
    """
    Returns (determined, outcome) where:
      - determined=True, outcome=True  → conditions are MET with known facts
      - determined=True, outcome=False → conditions are NOT MET with known facts
                                          (answer is a denial — no need to ask more)
      - determined=False, outcome=None → cannot determine from known facts alone

    Only returns determined=True when the evaluation is conclusive for ALL
    present facts and the result is unambiguous (e.g. a time-limit violation
    that no additional fact can override — the condition is False regardless
    of what other missing facts might be).
    """
    result = _try_eval_simple_condition(candidate_condition, facts)
    if result is None:
        return False, None
    return True, result


def generate_clarifying_question(
    missing_variables: List[str],
    context: str = "",
) -> str:
    """
    Stage 8 (part 2): generate a natural clarifying question via LLM.

    Only called when check_completeness returns missing variables AND
    is_outcome_already_determined() returns (False, None) — i.e. the
    outcome is genuinely undecided.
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