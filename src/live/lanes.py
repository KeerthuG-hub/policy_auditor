"""
src/live/lanes.py  —  Stage 10

Three functions, one per lane, each independently testable:
  - run_verified_lane: Z3-backed response with counterexample/proof.
  - run_standard_lane: bot-logic response without formal verification.
  - run_handoff_lane: escalate to human agent.

Each returns a LaneResult dataclass that Stage 11 (phrasing) consumes.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from src.core.schema import Finding, FindingStatus, Lane, Rule

logger = logging.getLogger(__name__)


@dataclass
class LaneResult:
    lane: Lane
    decision: str
    verified: bool = False
    rule: Optional[Rule] = None
    counterexample: Optional[Dict[str, Any]] = None
    handoff_reason: str = ""


def run_verified_lane(
    finding: Finding,
    facts: Dict[str, Any],
) -> LaneResult:
    """
    Verified lane: the solver has checked this rule pair.
    If it's a Match → the bot's action is policy-compliant for these facts.
    If it's a Contradiction → the bot would violate policy in this scenario.
    """
    if finding.status == FindingStatus.MATCH:
        decision = (
            f"Based on verified policy check: the action is compliant. "
            f"Rule: {finding.bot_rule.condition if finding.bot_rule else '?'} → "
            f"{finding.bot_rule.action if finding.bot_rule else '?'}"
        )
        return LaneResult(
            lane=Lane.VERIFIED,
            decision=decision,
            verified=True,
            rule=finding.bot_rule,
        )
    elif finding.status == FindingStatus.CONTRADICTION:
        decision = (
            f"Based on verified policy check: the bot's standard action would "
            f"violate policy in this scenario. The correct policy-based answer is: "
            f"{finding.policy_rule.action if finding.policy_rule else '?'}"
        )
        return LaneResult(
            lane=Lane.VERIFIED,
            decision=decision,
            verified=True,
            rule=finding.policy_rule,
            counterexample=finding.counterexample,
        )
    else:
        # Stale/Orphaned shouldn't reach verified lane, but handle gracefully
        return LaneResult(
            lane=Lane.STANDARD,
            decision="Unable to fully verify this response against policy.",
            verified=False,
        )


def run_standard_lane(
    bot_response: str = "",
) -> LaneResult:
    """
    Standard lane: bot logic response without formal verification.
    """
    decision = bot_response or "I can help with that based on our general guidelines."
    return LaneResult(
        lane=Lane.STANDARD,
        decision=decision,
        verified=False,
    )


def run_handoff_lane(
    reason: str = "escalation_triggered",
) -> LaneResult:
    """
    Handoff lane: transfer to human agent.
    """
    logger.info("Stage 10: HANDOFF — %s", reason)
    return LaneResult(
        lane=Lane.HANDOFF,
        decision="Let me connect you with a team member who can help you further.",
        verified=False,
        handoff_reason=reason,
    )
