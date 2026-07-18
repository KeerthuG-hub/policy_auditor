"""
test_solve.py — Tests for Stage 4 Z3 solver.
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.schema import Rule, Finding, FindingStatus, Source, TranslatedRule, TranslationStatus
from src.core.rule_matching import RulePair
from src.audit.solve import solve


class TestSolver:
    """Test the Z3 solver logic."""

    def test_compliant_pair_no_finding(self):
        """Identical constraints should produce no contradiction findings."""
        policy = Rule(
            id="policy_1",
            source=Source.POLICY,
            raw_text="Refund if purchased within 30 days",
            condition="days_since_purchase <= 30",
            action="refund_eligible == True",
        )
        bot = Rule(
            id="bot_1",
            source=Source.BOT,
            raw_text="Refund if purchased within 30 days",
            condition="days_since_purchase <= 30",
            action="refund_eligible == True",
        )
        pairs = [RulePair(policy_rule=policy, bot_rule=bot, shared_variables={"days_since_purchase", "refund_eligible"})]

        policy_tr = TranslatedRule(
            rule=policy,
            status=TranslationStatus.OK,
            condition_z3="days_since_purchase <= 30",
            action_z3="refund_eligible == True",
            variables={"days_since_purchase": "Int", "refund_eligible": "Bool"},
        )
        bot_tr = TranslatedRule(
            rule=bot,
            status=TranslationStatus.OK,
            condition_z3="days_since_purchase <= 30",
            action_z3="refund_eligible == True",
            variables={"days_since_purchase": "Int", "refund_eligible": "Bool"},
        )

        findings = solve(pairs, [policy_tr, bot_tr])

        # In the new solver, compliant pairs return a MATCH finding.
        # We assert that no CONTRADICTION finding is produced.
        contradictions = [f for f in findings if f.status == FindingStatus.CONTRADICTION]
        assert len(contradictions) == 0

        matches = [f for f in findings if f.status == FindingStatus.MATCH]
        assert len(matches) == 1

    def test_violation_detected(self):
        """Bot with stricter limit (or rather a limit that violates the policy) should produce a contradiction finding."""
        # Policy: days_since_purchase <= 30 implies refund_eligible == True
        # Bot: days_since_purchase <= 14 implies refund_eligible == True.
        # If days_since_purchase is 20, policy requires refund_eligible == True, but bot does NOT guarantee refund_eligible == True.
        policy = Rule(
            id="policy_2",
            source=Source.POLICY,
            raw_text="Refund if purchased within 30 days",
            condition="days_since_purchase <= 30",
            action="refund_eligible == True",
        )
        bot = Rule(
            id="bot_2",
            source=Source.BOT,
            raw_text="Refund if purchased within 14 days",
            condition="days_since_purchase <= 14",
            action="refund_eligible == True",
        )
        pairs = [RulePair(policy_rule=policy, bot_rule=bot, shared_variables={"days_since_purchase", "refund_eligible"})]

        policy_tr = TranslatedRule(
            rule=policy,
            status=TranslationStatus.OK,
            condition_z3="days_since_purchase <= 30",
            action_z3="refund_eligible == True",
            variables={"days_since_purchase": "Int", "refund_eligible": "Bool"},
        )
        bot_tr = TranslatedRule(
            rule=bot,
            status=TranslationStatus.OK,
            condition_z3="days_since_purchase <= 14",
            action_z3="refund_eligible == True",
            variables={"days_since_purchase": "Int", "refund_eligible": "Bool"},
        )

        findings = solve(pairs, [policy_tr, bot_tr])

        contradictions = [f for f in findings if f.status == FindingStatus.CONTRADICTION]
        assert len(contradictions) == 1
        assert contradictions[0].counterexample  # should have a counterexample

        # Check that the counterexample shows days_since_purchase between 15 and 30
        days = contradictions[0].counterexample.get("days_since_purchase")
        assert days is not None
        assert 14 < days <= 30

    def test_skips_invalid_z3(self):
        """Should return STALE (meaning skipped/unverified) where Z3 expressions are invalid/translation failed."""
        policy = Rule(
            id="p", source=Source.POLICY,
            raw_text="test", condition="invalid(", action="test",
        )
        bot = Rule(
            id="b", source=Source.BOT,
            raw_text="test", condition="x <= 5", action="y == True",
        )
        pairs = [RulePair(policy_rule=policy, bot_rule=bot, shared_variables={"x", "y"})]

        policy_tr = TranslatedRule(
            rule=policy,
            status=TranslationStatus.TRANSLATION_FAILED,
            failure_reason="Invalid syntax",
        )
        bot_tr = TranslatedRule(
            rule=bot,
            status=TranslationStatus.OK,
            condition_z3="x <= 5",
            action_z3="y == True",
            variables={"x": "Int", "y": "Bool"},
        )

        findings = solve(pairs, [policy_tr, bot_tr])

        contradictions = [f for f in findings if f.status == FindingStatus.CONTRADICTION]
        assert len(contradictions) == 0

        stales = [f for f in findings if f.status == FindingStatus.STALE]
        assert len(stales) == 1
