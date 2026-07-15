"""
src/audit/solve.py  —  Stage 4

Takes matched policy/bot rule pairs from core/rule_matching.py and
TranslatedRules from Stage 3. For each pair where both sides have
status=OK, asks Z3:

    "Is (policy_condition AND NOT bot_action) satisfiable?"

If SAT → the bot can behave in a way that violates the policy. The
satisfying assignment is the *counterexample*: a concrete scenario where
the policy says one thing and the bot does another.

Also handles unmatched rules:
  - Policy rule with no bot match → FindingStatus.STALE
  - Bot rule with no policy match → FindingStatus.ORPHANED
  - Both present, no SAT → FindingStatus.MATCH

No LLM import in this file. This is enforced structurally.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from src.core.rule_matching import RulePair
from src.core.schema import Finding, FindingStatus, TranslatedRule, TranslationStatus

logger = logging.getLogger(__name__)


def _extract_model_values(model: Any) -> Dict[str, Any]:
    """Convert a Z3 model into a plain Python dict for the counterexample."""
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


def _build_translated_index(
    translated: List[TranslatedRule],
) -> Dict[str, TranslatedRule]:
    """Index TranslatedRules by their underlying Rule.id."""
    return {tr.rule.id: tr for tr in translated}


def solve(
    pairs: List[RulePair],
    translated: List[TranslatedRule],
) -> List[Finding]:
    """
    Stage 4: for each rule pair, check whether the bot can violate the policy.

    Args:
        pairs: output of core/rule_matching.match_rules()
        translated: output of Stage 3 (translate_z3)

    Returns:
        List of Finding objects — one per pair.
    """
    import z3

    index = _build_translated_index(translated)
    findings: List[Finding] = []

    for pair in pairs:
        # --- Unmatched rules → Stale / Orphaned ---
        if pair.bot_rule is None:
            findings.append(Finding(
                policy_rule=pair.policy_rule,
                bot_rule=None,
                status=FindingStatus.STALE,
                detail=(
                    f"Policy rule '{pair.policy_rule.id}' has no matching bot rule. "  # type: ignore
                    f"The bot may not implement this policy."
                ),
            ))
            continue

        if pair.policy_rule is None:
            findings.append(Finding(
                policy_rule=None,
                bot_rule=pair.bot_rule,
                status=FindingStatus.ORPHANED,
                detail=(
                    f"Bot rule '{pair.bot_rule.id}' has no matching policy rule. "
                    f"It may be outdated or unauthorized."
                ),
            ))
            continue

        # --- Both rules exist → look up translations ---
        policy_tr = index.get(pair.policy_rule.id)
        bot_tr = index.get(pair.bot_rule.id)

        if not policy_tr or policy_tr.status != TranslationStatus.OK:
            findings.append(Finding(
                policy_rule=pair.policy_rule,
                bot_rule=pair.bot_rule,
                status=FindingStatus.STALE,
                detail=(
                    f"Policy rule '{pair.policy_rule.id}' could not be translated to Z3. "
                    f"Cannot formally verify."
                ),
            ))
            continue

        if not bot_tr or bot_tr.status != TranslationStatus.OK:
            findings.append(Finding(
                policy_rule=pair.policy_rule,
                bot_rule=pair.bot_rule,
                status=FindingStatus.STALE,
                detail=(
                    f"Bot rule '{pair.bot_rule.id}' could not be translated to Z3. "
                    f"Cannot formally verify."
                ),
            ))
            continue

        # --- Z3 check: policy_condition AND NOT bot_action ---
        solver = z3.Solver()
        solver.set("timeout", 5000)  # 5s timeout per pair

        try:
            # "Is there a scenario where the policy condition holds,
            #  but the bot action does NOT hold?"
            solver.add(policy_tr.condition_expr)
            solver.add(z3.Not(bot_tr.action_expr))

            result = solver.check()

            if result == z3.sat:
                model = solver.model()
                counterexample = _extract_model_values(model)
                findings.append(Finding(
                    policy_rule=pair.policy_rule,
                    bot_rule=pair.bot_rule,
                    status=FindingStatus.CONTRADICTION,
                    counterexample=counterexample,
                    detail=(
                        f"Policy rule '{pair.policy_rule.id}' can be violated by "
                        f"bot rule '{pair.bot_rule.id}'. Counterexample: {counterexample}"
                    ),
                ))
                logger.info(
                    "Stage 4: CONTRADICTION %s ↔ %s | %s",
                    pair.policy_rule.id, pair.bot_rule.id, counterexample,
                )
            elif result == z3.unsat:
                findings.append(Finding(
                    policy_rule=pair.policy_rule,
                    bot_rule=pair.bot_rule,
                    status=FindingStatus.MATCH,
                    detail=(
                        f"Bot rule '{pair.bot_rule.id}' is consistent with "
                        f"policy rule '{pair.policy_rule.id}'."
                    ),
                ))
                logger.info(
                    "Stage 4: MATCH %s ↔ %s ✓",
                    pair.policy_rule.id, pair.bot_rule.id,
                )
            else:
                # z3.unknown — treat as unverifiable
                findings.append(Finding(
                    policy_rule=pair.policy_rule,
                    bot_rule=pair.bot_rule,
                    status=FindingStatus.STALE,
                    detail=(
                        f"Z3 returned 'unknown' for pair "
                        f"'{pair.policy_rule.id}' ↔ '{pair.bot_rule.id}'. "
                        f"Treat as unverified."
                    ),
                ))
        except Exception as exc:
            logger.error(
                "Stage 4: solver error for %s ↔ %s: %s",
                pair.policy_rule.id, pair.bot_rule.id, exc,
            )
            findings.append(Finding(
                policy_rule=pair.policy_rule,
                bot_rule=pair.bot_rule,
                status=FindingStatus.STALE,
                detail=f"Solver error: {exc}",
            ))

    return findings
