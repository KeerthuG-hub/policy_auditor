"""Tests for policy-version comparison."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit.diff_versions import compare_versions
from src.core.rule_matching import RulePair
from src.core.schema import FindingStatus, Rule, Source


def test_unchanged_rule_text_is_consistent_without_translation():
    """Same rule text is accepted before any translation or Z3 work."""
    old = Rule(
        id="old-refund",
        source=Source.POLICY,
        raw_text="Refund orders purchased within 30 days.",
        condition="days <= 30",
        action="refund == true",
    )
    new = Rule(
        id="new-refund",
        source=Source.POLICY,
        raw_text="Refund orders purchased within 30 days.",
        condition="days_since_purchase <= 30",
        action="eligible_for_refund == true",
    )

    findings = compare_versions(
        [RulePair(old_rule=old, new_rule=new, shared_variables=set())],
        [],
    )

    assert len(findings) == 1
    assert findings[0].status == FindingStatus.CONSISTENT
    assert findings[0].detail == "Rule text is unchanged between versions."
