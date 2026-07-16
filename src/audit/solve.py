"""
src/audit/solve.py  —  Stage 4

Takes matched policy/bot rule pairs from core/rule_matching.py and
TranslatedRules from Stage 3. For each pair where both sides have
status=OK, asks Z3 whether the bot can violate the policy in a concrete
scenario. Uses src/core/z3_engine.py for thread-safe solver checks.

Also handles unmatched rules:
  - Policy rule with no bot match → FindingStatus.STALE
  - Bot rule with no policy match → FindingStatus.ORPHANED
  - Both present, no violation scenario → FindingStatus.MATCH

No LLM import in this file. This is enforced structurally.
"""
from __future__ import annotations

import logging
from typing import Dict, List

from src.core.rule_matching import RulePair
from src.core.schema import Finding, FindingStatus, TranslatedRule, TranslationStatus
from src.core.z3_engine import check_rule_compliance, merge_variable_maps, recompile_with_unified_vars

logger = logging.getLogger(__name__)


def _build_translated_index(
    translated: List[TranslatedRule],
) -> Dict[str, TranslatedRule]:
    """Index TranslatedRules by their underlying Rule.id."""
    return {tr.rule.id: tr for tr in translated}


def _unify_pair_expressions(
    policy_tr: TranslatedRule,
    bot_tr: TranslatedRule,
) -> tuple:
    """
    Recompile both rules with a unified variable namespace so paired
    rules compare the same symbols (fixes false contradictions from
    mismatched variable typing between policy and bot translations).
    """
    unified_vars = merge_variable_maps(policy_tr.variables, bot_tr.variables)
    return recompile_with_unified_vars(policy_tr, bot_tr, unified_vars)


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
    index = _build_translated_index(translated)
    findings: List[Finding] = []

    for pair in pairs:
        if pair.bot_rule is None:
            findings.append(Finding(
                policy_rule=pair.policy_rule,
                bot_rule=None,
                status=FindingStatus.STALE,
                detail=(
                    f"Policy rule '{pair.policy_rule.id}' has no matching bot rule. "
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

        try:
            (
                policy_condition,
                policy_action,
                bot_condition,
                bot_action,
            ) = _unify_pair_expressions(policy_tr, bot_tr)

            outcome, counterexample, reason = check_rule_compliance(
                policy_condition,
                policy_action,
                bot_condition,
                bot_action,
                shared_variables=pair.shared_variables,
            )

            if outcome == "Contradiction":
                findings.append(Finding(
                    policy_rule=pair.policy_rule,
                    bot_rule=pair.bot_rule,
                    status=FindingStatus.CONTRADICTION,
                    counterexample=counterexample,
                    detail=(
                        f"Policy rule '{pair.policy_rule.id}' can be violated by "
                        f"bot rule '{pair.bot_rule.id}'. {reason}. "
                        f"Counterexample: {counterexample}"
                    ),
                ))
                logger.info(
                    "Stage 4: CONTRADICTION %s ↔ %s | %s",
                    pair.policy_rule.id, pair.bot_rule.id, counterexample,
                )
            elif outcome == "Match":
                findings.append(Finding(
                    policy_rule=pair.policy_rule,
                    bot_rule=pair.bot_rule,
                    status=FindingStatus.MATCH,
                    detail=(
                        f"Bot rule '{pair.bot_rule.id}' is consistent with "
                        f"policy rule '{pair.policy_rule.id}'. {reason}"
                    ),
                ))
                logger.info(
                    "Stage 4: MATCH %s ↔ %s ✓",
                    pair.policy_rule.id, pair.bot_rule.id,
                )
            else:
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
