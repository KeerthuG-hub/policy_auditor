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
from typing import Any, Dict, List, Tuple

from src.core.schema import Rule, TranslatedRule, TranslationStatus
from src.core.variables import VariableRegistry
from src.core.z3_engine import compile_z3_expr, validate_z3_expression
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


def _normalize_variables(variables: Any) -> Dict[str, str]:
    if not isinstance(variables, dict):
        return {}
    normalized: Dict[str, str] = {}
    for var_name, var_type in variables.items():
        vtype = str(var_type).strip().capitalize()
        if vtype not in ("Int", "Real", "Bool", "Str"):
            vtype = "Int"
        normalized[str(var_name)] = vtype
    return normalized


def _validate_translation(
    condition_z3_str: str,
    action_z3_str: str,
    variables: Dict[str, str],
) -> Tuple[bool, str, Any, Any]:
    """Validate and compile a translation. Returns ok, error, cond_expr, act_expr."""
    if not condition_z3_str or not action_z3_str:
        return False, "Missing condition_z3 or action_z3", None, None

    if not validate_z3_expression(condition_z3_str):
        return False, f"Invalid condition_z3 syntax: {condition_z3_str[:120]}", None, None
    if not validate_z3_expression(action_z3_str):
        return False, f"Invalid action_z3 syntax: {action_z3_str[:120]}", None, None

    cond_expr, cond_err = compile_z3_expr(condition_z3_str, variables)
    act_expr, act_err = compile_z3_expr(action_z3_str, variables)

    if cond_err or act_err:
        return False, f"condition: {cond_err or 'OK'}, action: {act_err or 'OK'}", None, None

    return True, "", cond_expr, act_expr


def _write_review_queue(
    company: str,
    failed_rules: List[Dict[str, Any]],
) -> None:
    """Write translation-failed rules to data/<company>/review_queue.json."""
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
    """
    prompt_template = _load_prompt()
    if registry and hasattr(registry, "_types") and registry._types:
        vocab = ", ".join(sorted(registry._types.keys()))
        prompt_template += (
            "\n\nIMPORTANT: Use the following standard variables whenever possible. "
            "Do not invent new variables if an existing one fits the semantics:\n"
            f"{vocab}"
        )

    results: List[TranslatedRule] = []
    failed_queue: List[Dict[str, Any]] = []

    for rule in rules:
        prompt = prompt_template.replace("{condition}", rule.condition).replace("{action}", rule.action)

        try:
            raw = call_llm(
                system="You are a Z3/SMT expert. Output only the JSON object.",
                user=prompt,
                stage="translate_z3",
                cache_identity=f"translate_z3|{rule.condition}|{rule.action}",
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

        condition_z3_str = str(parsed.get("condition_z3", "")).strip()
        action_z3_str = str(parsed.get("action_z3", "")).strip()
        variables = _normalize_variables(parsed.get("variables", {}))

        for var_name, var_type in variables.items():
            try:
                registry.declare(var_name, var_type)  # type: ignore[arg-type]
            except ValueError as e:
                logger.warning("Stage 3: variable conflict for rule %s: %s", rule.id, e)

        ok, error, cond_expr, act_expr = _validate_translation(
            condition_z3_str, action_z3_str, variables,
        )

        if not ok:
            logger.warning("Stage 3: compile failed for rule %s: %s", rule.id, error)
            results.append(TranslatedRule(
                rule=rule,
                status=TranslationStatus.TRANSLATION_FAILED,
                condition_z3=condition_z3_str,
                action_z3=action_z3_str,
                variables=variables,
                failure_reason=error,
            ))
            failed_queue.append({
                "rule_id": rule.id,
                "condition_z3": condition_z3_str,
                "action_z3": action_z3_str,
                "error": error,
            })
        else:
            logger.info("Stage 3: rule %s → Z3 ✓", rule.id)
            results.append(TranslatedRule(
                rule=rule,
                status=TranslationStatus.OK,
                condition_expr=cond_expr,
                action_expr=act_expr,
                condition_z3=condition_z3_str,
                action_z3=action_z3_str,
                variables=variables,
            ))

    registry.save()
    if failed_queue:
        _write_review_queue(company, failed_queue)

    ok_count = sum(1 for r in results if r.status == TranslationStatus.OK)
    logger.info(
        "Stage 3 summary: %d/%d rules translated successfully",
        ok_count, len(results),
    )
    return results


# Backward-compatible alias for tests
_validate_z3_expression = validate_z3_expression
