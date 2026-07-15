"""
src/audit/translate_z3.py  —  Stage 3

The risky stage. Converts each Rule's condition/action strings into Z3
BoolRef expressions via the LLM, then tries to compile them. Anything
that doesn't compile cleanly gets status: TRANSLATION_FAILED and is written
to a review queue — never dropped, never guessed.

Only this file and solve.py are allowed to `import z3`. That boundary is
enforced by convention (and trivially checkable with grep).
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.core.schema import Rule, TranslatedRule, TranslationStatus
from src.core.variables import VariableRegistry
from src.llm.client import call_llm

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_prompt() -> str:
    return (_PROMPTS_DIR / "translate_z3.txt").read_text()


def _clean_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return text


def _make_z3_var(name: str, vtype: str) -> Any:
    """Create a Z3 variable from a name and type string."""
    import z3
    vtype = vtype.strip()
    if vtype == "Bool":
        return z3.Bool(name)
    elif vtype == "Real":
        return z3.Real(name)
    else:  # Int, Str-as-Int, or default
        return z3.Int(name)


def _compile_z3_expr(
    expr_str: str,
    variables: Dict[str, str],
) -> Tuple[Optional[Any], Optional[str]]:
    """
    Try to compile a Z3 expression string in a sandboxed context.

    Returns (z3_expr, None) on success, (None, error_message) on failure.
    """
    import z3

    # Build a context with z3 helpers + declared variables
    context: Dict[str, Any] = {
        "And": z3.And,
        "Or": z3.Or,
        "Not": z3.Not,
        "Implies": z3.Implies,
        "If": z3.If,
        "True": True,
        "False": False,
    }

    for var_name, var_type in variables.items():
        context[var_name] = _make_z3_var(var_name, var_type)

    try:
        result = eval(expr_str, {"__builtins__": {}}, context)
        # Verify it's actually a Z3 expression
        if not isinstance(result, (z3.BoolRef, z3.ArithRef, bool)):
            return None, f"Expression evaluated to {type(result).__name__}, expected BoolRef"
        return result, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _write_review_queue(
    company: str,
    failed_rules: List[Dict[str, Any]],
) -> None:
    """Write translation-failed rules to data/<company>/review_queue.json
    so a human can fix them. Append, don't overwrite."""
    path = _REPO_ROOT / "data" / company / "review_queue.json"
    existing: List[Dict[str, Any]] = []
    if path.exists():
        try:
            existing = json.loads(path.read_text())
        except json.JSONDecodeError:
            existing = []

    existing.extend(failed_rules)
    path.write_text(json.dumps(existing, indent=2))
    logger.info("Wrote %d failed translations to %s", len(failed_rules), path)


def translate_rules(
    rules: List[Rule],
    company: str,
    registry: VariableRegistry,
) -> List[TranslatedRule]:
    """
    Stage 3: translate each Rule's condition/action into Z3 expressions.

    For each rule:
    1. Send condition+action to LLM via translate_z3.txt prompt
    2. Parse the JSON response for condition_z3, action_z3, variables
    3. Try to compile both expressions with z3
    4. If compilation succeeds → TranslationStatus.OK
    5. If it fails → TranslationStatus.TRANSLATION_FAILED, write to review queue

    Variables encountered are registered in the VariableRegistry so
    Stage 7 (live fact extraction) can use the same types.
    """
    prompt_template = _load_prompt()
    results: List[TranslatedRule] = []
    failed_queue: List[Dict[str, Any]] = []

    for rule in rules:
        prompt = prompt_template.replace("{condition}", rule.condition).replace("{action}", rule.action)

        try:
            raw = call_llm(
                system="You are a Z3/SMT expert. Output only the JSON object.",
                user=prompt,
                stage="translate_z3",
            )
        except Exception as exc:
            logger.error("Stage 3: LLM call failed for rule %s: %s", rule.id, exc)
            results.append(TranslatedRule(
                rule=rule,
                status=TranslationStatus.TRANSLATION_FAILED,
                failure_reason=f"LLM call failed: {exc}",
            ))
            failed_queue.append({"rule_id": rule.id, "reason": str(exc)})
            continue

        # Parse JSON
        cleaned = _clean_json(raw)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.warning("Stage 3: JSON parse failed for rule %s: %s", rule.id, exc)
            results.append(TranslatedRule(
                rule=rule,
                status=TranslationStatus.TRANSLATION_FAILED,
                failure_reason=f"JSON parse failed: {exc}",
            ))
            failed_queue.append({"rule_id": rule.id, "reason": f"JSON: {exc}", "raw": raw[:500]})
            continue

        condition_z3_str = parsed.get("condition_z3", "")
        action_z3_str = parsed.get("action_z3", "")
        variables = parsed.get("variables", {})

        if not isinstance(variables, dict):
            variables = {}

        # Register variables in the shared registry
        for var_name, var_type in variables.items():
            try:
                # Normalize type strings
                vtype = var_type.strip().capitalize()
                if vtype not in ("Int", "Real", "Bool", "Str"):
                    vtype = "Int"
                registry.declare(var_name, vtype)  # type: ignore[arg-type]
            except ValueError as e:
                logger.warning("Stage 3: variable conflict for rule %s: %s", rule.id, e)

        # Compile condition
        cond_expr, cond_err = _compile_z3_expr(condition_z3_str, variables)

        # Compile action
        act_expr, act_err = _compile_z3_expr(action_z3_str, variables)

        if cond_err or act_err:
            failure = f"condition: {cond_err or 'OK'}, action: {act_err or 'OK'}"
            logger.warning("Stage 3: compile failed for rule %s: %s", rule.id, failure)
            results.append(TranslatedRule(
                rule=rule,
                status=TranslationStatus.TRANSLATION_FAILED,
                variables=variables,
                failure_reason=failure,
            ))
            failed_queue.append({
                "rule_id": rule.id,
                "condition_z3": condition_z3_str,
                "action_z3": action_z3_str,
                "error": failure,
            })
        else:
            logger.info("Stage 3: rule %s → Z3 ✓", rule.id)
            results.append(TranslatedRule(
                rule=rule,
                status=TranslationStatus.OK,
                condition_expr=cond_expr,
                action_expr=act_expr,
                variables=variables,
            ))

    # Persist registry and write review queue
    registry.save()
    if failed_queue:
        _write_review_queue(company, failed_queue)

    ok_count = sum(1 for r in results if r.status == TranslationStatus.OK)
    logger.info(
        "Stage 3 summary: %d/%d rules translated successfully",
        ok_count, len(results),
    )
    return results
