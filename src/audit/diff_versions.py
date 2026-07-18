"""Formal outcome comparison for two policy versions."""
from __future__ import annotations

from typing import Dict, List

from src.core.rule_matching import RulePair
from src.core.schema import Finding, FindingStatus, TranslatedRule, TranslationStatus
from src.core.z3_engine import check_sat, merge_variable_maps, recompile_with_unified_vars


def compare_versions(pairs: List[RulePair], translated: List[TranslatedRule]) -> List[Finding]:
    """Find rules added, removed, untranslatable, or semantically drifted."""
    by_id: Dict[str, TranslatedRule] = {item.rule.id: item for item in translated}
    findings: List[Finding] = []
    for pair in pairs:
        if pair.old_rule is None:
            findings.append(Finding(None, pair.new_rule, FindingStatus.NEW_RULE, detail="This rule was added in the newer policy."))
            continue
        if pair.new_rule is None:
            findings.append(Finding(pair.old_rule, None, FindingStatus.REMOVED_RULE, detail="This rule is not present in the newer policy."))
            continue

        # Identical wording does not need a semantic solver check. Independent
        # translations of the same text may use different variable names or
        # types, which can otherwise make translation noise look like drift.
        old_text = (pair.old_rule.raw_text or f"{pair.old_rule.condition} -> {pair.old_rule.action}").strip()
        new_text = (pair.new_rule.raw_text or f"{pair.new_rule.condition} -> {pair.new_rule.action}").strip()
        if old_text == new_text:
            findings.append(Finding(
                pair.old_rule,
                pair.new_rule,
                FindingStatus.CONSISTENT,
                detail="Rule text is unchanged between versions.",
            ))
            continue

        old = by_id.get(pair.old_rule.id)
        new = by_id.get(pair.new_rule.id)
        if not old or not new or old.status != TranslationStatus.OK or new.status != TranslationStatus.OK:
            findings.append(Finding(pair.old_rule, pair.new_rule, FindingStatus.STALE, detail="This change needs review because one or both rules could not be analyzed."))
            continue
        try:
            variables = merge_variable_maps(old.variables, new.variables)
            old_cond, old_action, new_cond, new_action = recompile_with_unified_vars(old, new, variables)
            # Compare the outcome of each complete rule, not only actions in
            # their overlapping conditions. This detects a changed eligibility
            # window even when both versions use the same action text.
            result, counterexample = check_sat([(old_cond & old_action) != (new_cond & new_action)])
            if result == "sat":
                findings.append(Finding(pair.old_rule, pair.new_rule, FindingStatus.DRIFTED, counterexample, "This policy change can produce a different customer outcome."))
            elif result == "unknown":
                findings.append(Finding(pair.old_rule, pair.new_rule, FindingStatus.STALE, detail="This change could not be fully analyzed."))
            else:
                findings.append(Finding(pair.old_rule, pair.new_rule, FindingStatus.CONSISTENT, detail="No differing outcome was found for this rule pair."))
        except Exception as exc:
            findings.append(Finding(pair.old_rule, pair.new_rule, FindingStatus.STALE, detail=f"This change needs review: {exc}"))
    return findings
