"""
test_translate_z3.py — Day-1 validation tests for Z3 translation.

Uses hand-written rules from fixtures to de-risk Stage 3.
"""

import json
import pytest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit.translate_z3 import _validate_z3_expression
from src.core.variables import VarSpec, VarType, VariableRegistry


FIXTURES_DIR = Path(__file__).parent / "fixtures"


class TestZ3Validation:
    """Test Z3 expression validation."""

    def test_valid_simple_expression(self):
        """Basic Z3-style expression should pass validation."""
        assert _validate_z3_expression("And(x <= 30, y == 1)") is True

    def test_valid_implies(self):
        assert _validate_z3_expression("Implies(x == True, y > 0)") is True

    def test_invalid_syntax(self):
        """Broken syntax should fail."""
        assert _validate_z3_expression("And(x <= 30,") is False

    def test_empty_expression(self):
        assert _validate_z3_expression("") is False

    def test_nested_expression(self):
        expr = "And(Or(x == 1, y == 2), Not(z == 3))"
        assert _validate_z3_expression(expr) is True


class TestHandWrittenRules:
    """Validate against hand-written fixture rules."""

    @pytest.fixture
    def rules(self):
        path = FIXTURES_DIR / "hand_written_rules.json"
        with open(path) as f:
            return json.load(f)

    def test_fixture_rules_exist(self, rules):
        """Fixture should have at least 2 rules."""
        assert len(rules) >= 2

    def test_fixture_rules_have_z3(self, rules):
        """Each fixture rule should have a valid z3_expression."""
        for rule in rules:
            assert "z3_expression" in rule
            assert _validate_z3_expression(rule["z3_expression"]) is True

    def test_fixture_rules_have_variables(self, rules):
        """Each fixture rule should list its variables."""
        for rule in rules:
            assert "variables" in rule
            assert len(rule["variables"]) > 0


class TestVariableRegistry:
    """Test the variable registry."""

    def test_register_and_get(self):
        reg = VariableRegistry()
        spec = VarSpec(name="x", var_type=VarType.INT)
        reg.register(spec)
        assert reg.has("x")
        assert reg.get("x") == spec

    def test_z3_declarations(self):
        reg = VariableRegistry()
        reg.register(VarSpec(name="count", var_type=VarType.INT))
        reg.register(VarSpec(name="active", var_type=VarType.BOOL))
        decls = reg.to_z3_declarations()
        assert "count = Int('count')" in decls
        assert "active = Bool('active')" in decls

    def test_enum_type(self):
        reg = VariableRegistry()
        reg.register(VarSpec(
            name="status",
            var_type=VarType.ENUM,
            enum_values=["open", "closed", "pending"],
        ))
        decls = reg.to_z3_declarations()
        assert "Int('status')" in decls
        assert "enum:" in decls
