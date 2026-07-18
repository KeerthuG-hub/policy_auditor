"""Regression tests for live-chat session state."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api.chat_routes import _customer_context, _merge_session_facts, _required_vars_for_rule, _session_facts
from src.live.retrieval import top_relevant_chunks
from src.core.schema import ChatTurn, FactSet, Rule
from src.core.schema import Chunk, Source


def test_session_facts_survive_a_later_partial_extraction():
    session_id = "retain-facts-test"
    _session_facts.pop(session_id, None)

    initial = _merge_session_facts(
        session_id,
        FactSet(facts={"days_since_purchase": 20, "item_used": False}),
    )
    updated = _merge_session_facts(session_id, FactSet(facts={"return_reason": "model_variation"}))

    assert initial.facts["item_used"] is False
    assert updated.facts == {
        "days_since_purchase": 20,
        "item_used": False,
        "return_reason": "model_variation",
    }


def test_customer_context_includes_the_original_request_and_follow_up():
    turns = [
        ChatTurn(session_id="context-test", role="customer", text="Can I get a refund after 20 days?"),
        ChatTurn(session_id="context-test", role="assistant", text="Was the item used?"),
        ChatTurn(session_id="context-test", role="customer", text="No, it is unused."),
    ]

    context = _customer_context(turns)

    assert "refund" in context
    assert "20 days" in context
    assert "unused" in context


def test_retrieval_uses_the_original_topic_when_a_follow_up_is_brief():
    chunks = [
        Chunk(heading="Returns", text="Refunds are available within 14 days.", order=0, source=Source.POLICY),
        Chunk(heading="Shipping", text="Express delivery takes two days.", order=1, source=Source.POLICY),
    ]

    context = "Can I get a refund for an item I bought 20 days ago?\nNot what I expected."
    relevant = top_relevant_chunks(chunks, context, k=1)

    assert relevant[0].heading == "Returns"


def test_only_rule_conditions_are_required_customer_facts():
    rule = Rule(
        id="rule",
        source=Source.POLICY,
        raw_text="",
        condition="days_since_purchase <= 14 AND item_unused == True",
        action="offer_full_refund == True",
    )

    assert _required_vars_for_rule(rule) == ["days_since_purchase", "item_unused"]


def test_customer_evidence_normalises_case_and_punctuation():
    from src.live.extract_facts import _customer_evidence

    evidence = _customer_evidence([
        ChatTurn(session_id="evidence", role="customer", text="I bought it 20 days ago!"),
    ])

    assert "bought it 20 days ago" in evidence
