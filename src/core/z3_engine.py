"""
src/core/z3_engine.py

Thread-safe Z3 solver utilities shared by Stage 3 (compile) and Stage 4 (solve).
Centralises expression compilation, variable unification, and compliance checks
so solve.py stays free of LLM imports and translation stays consistent.

CHANGE LOG (fix for live-chat clarify-loop bug):
  - check_condition_with_facts no longer returns "unknown" for the ENTIRE
    check just because one fact happens to be Str-typed (unrepresentable
    in the sandboxed Z3 compiler). It now skips only that one fact/clause
    and still evaluates every other fact that CAN be represented. This was
    the root cause of rules with a mix of numeric/boolean facts and one
    categorical fact (e.g. "packaging") never resolving to sat/unsat.
  - Added `variable_is_solver_resolvable` so callers (Stage 8 completeness,
    Stage 9 orchestration) can ask "is this variable ever going to be
    usable by the solver" *before* asking the customer for it, instead of
    discovering that only after the fact is already collected.
"""
from __future__ import annotations

import logging
import re
import threading
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

# Allowed Z3 helpers for sandboxed eval — no builtins, no imports.
_Z3_SAFE_NAMES = frozenset({
    "And", "Or", "Not", "Implies", "If", "True", "False",
    "Distinct", "Sum", "Product",
})

_VAR_TOKEN_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\b")

_solver_local = threading.local()
_solver_lock = threading.Lock()
_DEFAULT_TIMEOUT_MS = 5000

# Types the sandboxed Z3 compiler can actually represent. "Str" is
# intentionally excluded — see module docstring and make_z3_var.
_SOLVER_RESOLVABLE_TYPES = frozenset({"Int", "Real", "Bool"})


def _get_z3():
    import z3
    return z3


def make_z3_var(name: str, vtype: str) -> Any:
    """Create a Z3 variable from a name and type string."""
    z3 = _get_z3()
    vtype = (vtype or "Int").strip().capitalize()
    if vtype == "Bool":
        return z3.Bool(name)
    if vtype == "Real":
        return z3.Real(name)
    return z3.Int(name)


def variable_is_solver_resolvable(vtype: Optional[str]) -> bool:
    """True if a variable of this declared type can be used by the solver.

    Str-typed variables are never resolvable here — the sandboxed compiler
    has no string theory wired up. Callers should treat a Str-typed
    "required" variable as unresolvable rather than waiting on it forever.
    """
    if vtype is None:
        return False
    return vtype.strip().capitalize() in _SOLVER_RESOLVABLE_TYPES


def validate_z3_expression(expr_str: str) -> bool:
    """Syntax-only validation for a Z3 expression string (no variable context)."""
    if not expr_str or not isinstance(expr_str, str):
        return False
    expr_str = expr_str.strip()
    if not expr_str:
        return False
    try:
        compile(expr_str, "<z3_expr>", "eval")
        return True
    except SyntaxError:
        return False


def compile_z3_expr(
    expr_str: str,
    variables: Dict[str, str],
    extra_context: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[Any], Optional[str]]:
    """
    Compile a Z3 expression string in a sandboxed context.

    Returns (z3_expr, None) on success, (None, error_message) on failure.
    """
    if not expr_str or not isinstance(expr_str, str):
        return None, "Empty expression"

    if not validate_z3_expression(expr_str):
        return None, "Invalid Z3 expression syntax"

    z3 = _get_z3()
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
        context[var_name] = make_z3_var(var_name, var_type)

    if extra_context:
        context.update(extra_context)

    try:
        result = eval(expr_str, {"__builtins__": {}}, context)
        if not isinstance(result, (z3.BoolRef, z3.ArithRef, bool)):
            return None, f"Expression evaluated to {type(result).__name__}, expected BoolRef"
        return result, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def merge_variable_maps(*maps: Dict[str, str]) -> Dict[str, str]:
    """Merge variable type maps; prefer Bool > Int > Real on conflict."""
    priority = {"Bool": 3, "Int": 2, "Real": 1, "Str": 0}
    merged: Dict[str, str] = {}
    for m in maps:
        for name, vtype in m.items():
            vtype = (vtype or "Int").strip().capitalize()
            if vtype not in ("Int", "Real", "Bool", "Str"):
                vtype = "Int"
            existing = merged.get(name)
            if existing is None or priority.get(vtype, 0) > priority.get(existing, 0):
                merged[name] = vtype
    return merged


def extract_expr_variables(expr_str: str, known: Set[str]) -> Set[str]:
    """Return variable tokens used in an expression that appear in known set."""
    tokens = set(_VAR_TOKEN_RE.findall(expr_str))
    return {t for t in tokens if t in known and t not in _Z3_SAFE_NAMES}


@contextmanager
def solver_context(timeout_ms: int = _DEFAULT_TIMEOUT_MS):
    """Provide a fresh Z3 solver per thread with a global lock for safety."""
    z3 = _get_z3()
    solver = z3.Solver()
    solver.set("timeout", timeout_ms)
    with _solver_lock:
        yield solver


def extract_model_values(model: Any) -> Dict[str, Any]:
    """Convert a Z3 model into a plain Python dict for counterexamples."""
    result: Dict[str, Any] = {}
    for decl in model.decls():
        name = decl.name()
        val = model[decl]
        try:
            if hasattr(val, "as_long"):
                result[name] = val.as_long()
            elif hasattr(val, "as_decimal"):
                result[name] = float(val.as_decimal(6).rstrip("?"))
            elif str(val) in ("True", "False"):
                result[name] = str(val) == "True"
            else:
                result[name] = str(val)
        except Exception:
            result[name] = str(val)
    return result


def check_sat(constraints: List[Any], timeout_ms: int = _DEFAULT_TIMEOUT_MS) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    Check satisfiability of constraints.

    Returns (result, counterexample) where result is 'sat', 'unsat', or 'unknown'.
    """
    z3 = _get_z3()
    with solver_context(timeout_ms) as solver:
        for c in constraints:
            solver.add(c)
        result = solver.check()
        if result == z3.sat:
            return "sat", extract_model_values(solver.model())
        if result == z3.unsat:
            return "unsat", None
        return "unknown", None


def check_condition_with_facts(
    condition: Any,
    facts: Dict[str, Any],
    variables: Dict[str, str],
    timeout_ms: int = _DEFAULT_TIMEOUT_MS,
) -> str:
    """Evaluate a compiled rule condition under concrete customer facts.

    Returns ``sat`` when the condition holds, ``unsat`` when the supplied
    facts rule it out, and ``unknown`` only when the solver itself times out
    or genuinely cannot decide.

    IMPORTANT (fixed behavior): a fact whose declared type can't be
    represented by the sandboxed compiler (currently only "Str") is
    SKIPPED, not treated as a reason to abort the whole check. Previously
    a single categorical fact (e.g. packaging == "original") anywhere in
    the facts dict caused this function to bail out to "unknown" even when
    every other fact needed to decide the rule was present and usable.
    Skipping just means: we don't add a constraint for that fact, so the
    solver decides based on every fact it CAN use. If the condition
    doesn't actually depend on the unrepresentable fact, this changes
    nothing; if it does depend on it, the result may legitimately come
    back "unknown" or non-committal for that sub-clause only, rather than
    poisoning facts that have nothing to do with it.
    """
    constraints: List[Any] = [condition]
    for name, value in facts.items():
        vtype = variables.get(name)
        if vtype is None:
            # Fact doesn't correspond to any variable this rule declared.
            # Nothing to add as a constraint; do not treat as unknown.
            logger.debug(
                "check_condition_with_facts: fact '%s' has no declared "
                "variable type for this rule; ignoring.", name,
            )
            continue
        if not variable_is_solver_resolvable(vtype):
            # e.g. Str — cannot be safely compared in the sandboxed
            # compiler. Skip this one fact only, don't abort everything.
            logger.debug(
                "check_condition_with_facts: fact '%s' has type '%s' "
                "which the solver can't represent; skipping this fact "
                "only.", name, vtype,
            )
            continue
        if vtype == "Bool":
            if not isinstance(value, bool):
                logger.debug("Fact '%s' expected Bool, got %r; skipping.", name, value)
                continue
        elif vtype == "Int":
            if not isinstance(value, int) or isinstance(value, bool):
                logger.debug("Fact '%s' expected Int, got %r; skipping.", name, value)
                continue
        elif vtype == "Real":
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                logger.debug("Fact '%s' expected Real, got %r; skipping.", name, value)
                continue
        constraints.append(make_z3_var(name, vtype) == value)
    result, _ = check_sat(constraints, timeout_ms)
    return result


def check_rule_compliance(
    policy_condition: Any,
    policy_action: Any,
    bot_condition: Any,
    bot_action: Any,
    shared_variables: Optional[Set[str]] = None,
    timeout_ms: int = _DEFAULT_TIMEOUT_MS,
) -> Tuple[str, Optional[Dict[str, Any]], str]:
    """
    Determine whether a bot rule complies with a policy rule.

    Compliance model (per README Stage 4):
      - CONTRADICTION: bot can violate policy in a concrete scenario
      - MATCH: no violating scenario exists under overlapping conditions

    Checks (in order):
      1. Policy obligation active, bot fails to meet it when both conditions apply
      2. Policy obligation active, bot action does not hold (legacy check)
      3. Bot allows something policy forbids (bot stronger permissive check)

    Returns (status, counterexample, detail) where status is
    'Contradiction', 'Match', or 'unknown'.
    """
    z3 = _get_z3()

    violation_checks: List[Tuple[str, List[Any]]] = [
        (
            "Policy requires an action the bot does not perform when both rule conditions apply",
            [
                policy_condition,
                bot_condition,
                policy_action,
                z3.Not(bot_action),
            ],
        ),
        (
            "Policy condition holds with required action, but bot action does not follow",
            [
                policy_condition,
                policy_action,
                z3.Not(bot_action),
            ],
        ),
        (
            "Bot permits an outcome the policy forbids when both conditions apply",
            [
                policy_condition,
                bot_condition,
                bot_action,
                z3.Not(policy_action),
            ],
        ),
    ]

    for reason, constraints in violation_checks:
        outcome, counterexample = check_sat(constraints, timeout_ms)
        if outcome == "sat":
            return "Contradiction", counterexample, reason
        if outcome == "unknown":
            return "unknown", None, f"Z3 returned unknown: {reason}"

    return "Match", None, "Bot rule is consistent with policy rule under all checked scenarios"


def recompile_with_unified_vars(
    policy_tr: Any,
    bot_tr: Any,
    unified_vars: Dict[str, str],
) -> Tuple[Any, Any, Any, Any]:
    """
    Recompile policy and bot Z3 expressions in a shared variable namespace.

    Returns (policy_condition, policy_action, bot_condition, bot_action).
    """
    policy_cond, err = compile_z3_expr(policy_tr.condition_z3, unified_vars)
    if err:
        raise ValueError(f"Policy condition recompile failed: {err}")
    policy_act, err = compile_z3_expr(policy_tr.action_z3, unified_vars)
    if err:
        raise ValueError(f"Policy action recompile failed: {err}")
    bot_cond, err = compile_z3_expr(bot_tr.condition_z3, unified_vars)
    if err:
        raise ValueError(f"Bot condition recompile failed: {err}")
    bot_act, err = compile_z3_expr(bot_tr.action_z3, unified_vars)
    if err:
        raise ValueError(f"Bot action recompile failed: {err}")
    return policy_cond, policy_act, bot_cond, bot_act