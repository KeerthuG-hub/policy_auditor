"""Live policy conditions must be evaluated before actions are stated."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.z3_engine import check_condition_with_facts, compile_z3_expr


pytest.importorskip("z3")


def test_purchase_outside_a_rule_window_does_not_satisfy_condition():
    condition, error = compile_z3_expr("days_since_purchase <= 14", {"days_since_purchase": "Int"})

    assert error is None
    assert check_condition_with_facts(condition, {"days_since_purchase": 20}, {"days_since_purchase": "Int"}) == "unsat"


def test_purchase_inside_a_rule_window_satisfies_condition():
    condition, error = compile_z3_expr("days_since_purchase <= 14", {"days_since_purchase": "Int"})

    assert error is None
    assert check_condition_with_facts(condition, {"days_since_purchase": 10}, {"days_since_purchase": "Int"}) == "sat"
