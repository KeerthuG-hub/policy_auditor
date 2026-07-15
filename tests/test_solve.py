"""
test_solve.py — Tests for Stage 4 Z3 solver.
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.schema import Rule, RulePair, RuleSource, Severity
from src.core.variables import VarSpec, VarType, get_registry


class TestSolver:
    """Test the Z3 solver logic."""

    @pytest.fixture(autouse=True)
    def setup_registry(self):
        """Setup a clean variable registry for each test."""
        registry = get_registry()
        registry.clear()
        registry.register(VarSpec(name="days_since_purchase", var_type=VarType.INT))
        registry.register(VarSpec(name="item_condition", var_type=VarType.INT))
        registry.register(VarSpec(name="refund_amount", var_type=VarType.REAL))
        yield
        registry.clear()

    def test_compliant_pair_no_finding(self):
        """Identical constraints should produce no findings."""
        try:
            from src.audit.solve import solve_rule_pairs
        except ImportError:
            pytest.skip("z3-solver not installed")

        policy = Rule(
            id="policy_1",
            source=RuleSource.POLICY,
            natural_language="Refund if purchased within 30 days",
            z3_expression="days_since_purchase <= 30",
            z3_valid=True,
        )
        bot = Rule(
            id="bot_1",
            source=RuleSource.BOT_LOGIC,
            natural_language="Refund if purchased within 30 days",
            z3_expression="days_since_purchase <= 30",
            z3_valid=True,
        )
        pairs = [RulePair(policy_rule=policy, bot_rule=bot, similarity_score=1.0)]
        findings = solve_rule_pairs(pairs)
        assert len(findings) == 0

    def test_violation_detected(self):
        """Bot with stricter limit should produce a finding."""
        try:
            from src.audit.solve import solve_rule_pairs
        except ImportError:
            pytest.skip("z3-solver not installed")

        policy = Rule(
            id="policy_2",
            source=RuleSource.POLICY,
            natural_language="Refund if purchased within 30 days",
            z3_expression="days_since_purchase <= 30",
            z3_valid=True,
        )
        bot = Rule(
            id="bot_2",
            source=RuleSource.BOT_LOGIC,
            natural_language="Refund if purchased within 14 days",
            z3_expression="days_since_purchase <= 14",
            z3_valid=True,
        )
        pairs = [RulePair(policy_rule=policy, bot_rule=bot, similarity_score=0.9)]
        findings = solve_rule_pairs(pairs)
        assert len(findings) == 1
        assert findings[0].counterexample  # should have a counterexample

    def test_skips_invalid_z3(self):
        """Should skip pairs where Z3 expressions are invalid."""
        try:
            from src.audit.solve import solve_rule_pairs
        except ImportError:
            pytest.skip("z3-solver not installed")

        policy = Rule(
            id="p", source=RuleSource.POLICY,
            natural_language="test", z3_expression="invalid(", z3_valid=False,
        )
        bot = Rule(
            id="b", source=RuleSource.BOT_LOGIC,
            natural_language="test", z3_expression="x <= 5", z3_valid=True,
        )
        pairs = [RulePair(policy_rule=policy, bot_rule=bot)]
        findings = solve_rule_pairs(pairs)
        assert len(findings) == 0
