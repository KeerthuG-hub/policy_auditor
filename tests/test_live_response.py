"""Customer-facing outcomes must cite the matched policy evidence."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.schema import Rule, Source
from src.live.lanes import run_condition_not_met_lane


def test_unsatisfied_outcome_cites_policy_and_relevant_fact():
    rule = Rule(
        id="window",
        source=Source.POLICY,
        raw_text="Full refund is available within 14 days of purchase.",
        condition="days_since_purchase <= 14",
        action="refund_approved == True",
        condition_evidence={"days_since_purchase": "within 14 days"},
    )

    result = run_condition_not_met_lane(rule, {"days_since_purchase": 20})

    assert "within 14 days" in result.decision
    assert "days since purchase: 20" in result.decision
    assert result.verified
