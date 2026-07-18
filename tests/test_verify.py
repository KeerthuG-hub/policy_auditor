"""
test_verify.py — Tests for the Stage 4/5 ground-truth verifier.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit.verify import verify_findings
from src.core.rule_matching import RulePair
from src.core.schema import Finding, FindingStatus, Rule, Source


def _rule(rid: str) -> Rule:
    return Rule(id=rid, source=Source.POLICY, raw_text="x", condition="a", action="b")


class TestVerifyFindings:
    def test_clean_run_passes(self):
        p, b = _rule("p1"), _rule("b1")
        pairs = [RulePair(policy_rule=p, bot_rule=b, shared_variables=set())]
        findings = [Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH)]
        report = verify_findings(pairs, findings, findings)
        assert report.ok
        assert not report.errors

    def test_missing_counterexample_on_contradiction_fails(self):
        p, b = _rule("p2"), _rule("b2")
        pairs = [RulePair(policy_rule=p, bot_rule=b, shared_variables=set())]
        findings = [Finding(policy_rule=p, bot_rule=b, status=FindingStatus.CONTRADICTION, counterexample=None)]
        report = verify_findings(pairs, findings, findings)
        assert not report.ok
        assert any("counterexample" in e for e in report.errors)

    def test_pair_count_mismatch_fails(self):
        p, b = _rule("p3"), _rule("b3")
        pairs = [
            RulePair(policy_rule=p, bot_rule=b, shared_variables=set()),
            RulePair(policy_rule=_rule("p4"), bot_rule=_rule("b4"), shared_variables=set()),
        ]
        findings = [Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH)]
        report = verify_findings(pairs, findings, findings)
        assert not report.ok
        assert any("mismatch" in e for e in report.errors)

    def test_duplicate_pair_after_dedup_fails(self):
        p, b = _rule("p5"), _rule("b5")
        pairs = [RulePair(policy_rule=p, bot_rule=b, shared_variables=set())]
        dupes = [
            Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH),
            Finding(policy_rule=p, bot_rule=b, status=FindingStatus.MATCH),
        ]
        report = verify_findings(pairs, dupes, dupes)
        assert not report.ok
        assert any("duplicate" in e.lower() for e in report.errors)