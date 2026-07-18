"""Evidence requirements for live-chat policy rules."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.audit.extract_rules import _parse_rules_json
from src.core.schema import Source
from src.live.audit_cache import _parse_selected_rule_id
from src.core.schema import Rule, TranslatedRule, TranslationStatus


def test_rule_with_exact_evidence_is_retained():
    raw = '''[{"id": "refund", "raw_text": "Refunds are available within 14 days.", "condition": "days_since_purchase <= 14", "action": "refund_approved == True", "condition_evidence": {"days_since_purchase": "within 14 days"}}]'''

    rules = _parse_rules_json(raw, Source.POLICY, "Returns")

    assert len(rules) == 1
    assert rules[0].condition_evidence == {"days_since_purchase": "within 14 days"}


def test_rule_missing_condition_evidence_is_excluded():
    raw = '''[{"id": "refund", "raw_text": "Refunds are available within 14 days.", "condition": "days_since_purchase <= 14", "action": "refund_approved == True", "condition_evidence": {}}]'''

    rules = _parse_rules_json(raw, Source.POLICY, "Returns")

    assert rules == []


def test_selector_rejects_an_id_not_in_its_candidate_set():
    candidate = TranslatedRule(
        rule=Rule(id="eligible", source=Source.POLICY, raw_text="", condition="", action=""),
        status=TranslationStatus.OK,
    )

    assert _parse_selected_rule_id('{"rule_id": "other"}', [candidate]) is None
