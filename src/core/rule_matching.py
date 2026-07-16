"""
src/core/rule_matching.py

Pairs policy rules with bot rules that appear to address the "same" topic,
so Stage 4 (solve.py) knows which pairs to ask Z3 about.

v1 approach: match on overlapping variable names and/or topic_hint.
Isolated in its own file so matching heuristics can evolve without
touching the solver.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from src.core.schema import Rule, Source

_VAR_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

_STOPWORDS = {
    "and", "or", "not", "true", "false", "if", "then",
}


def extract_variable_names(condition_or_action: str) -> Set[str]:
    tokens = _VAR_RE.findall(condition_or_action)
    return {t for t in tokens if t.lower() not in _STOPWORDS and not t.isdigit()}


def _normalize_topic(topic: Optional[str]) -> str:
    if not topic:
        return ""
    return re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_")


def _topic_overlap(a: Optional[str], b: Optional[str]) -> bool:
    ta, tb = _normalize_topic(a), _normalize_topic(b)
    if not ta or not tb:
        return False
    return ta == tb or ta in tb or tb in ta


@dataclass
class RulePair:
    policy_rule: Optional[Rule]
    bot_rule: Optional[Rule]
    shared_variables: Set[str]


def _pair_score(policy_vars: Set[str], bot_vars: Set[str], policy: Rule, bot: Rule) -> int:
    shared = policy_vars & bot_vars
    score = len(shared) * 10
    if _topic_overlap(policy.topic_hint, bot.topic_hint):
        score += 5
    return score


def match_rules(rules: List[Rule]) -> List[RulePair]:
    """Returns candidate pairs (policy, bot) plus unmatched rules."""
    policy_rules = [r for r in rules if r.source == Source.POLICY]
    bot_rules = [r for r in rules if r.source == Source.BOT]

    policy_vars: Dict[str, Set[str]] = {
        r.id: extract_variable_names(r.condition + " " + r.action) for r in policy_rules
    }
    bot_vars: Dict[str, Set[str]] = {
        r.id: extract_variable_names(r.condition + " " + r.action) for r in bot_rules
    }

    pairs: List[RulePair] = []
    matched_policy_ids: Set[str] = set()
    matched_bot_ids: Set[str] = set()

    # Greedy best-match pairing: each policy rule gets its highest-scoring bot
    for p in policy_rules:
        best_bot: Optional[Rule] = None
        best_shared: Set[str] = set()
        best_score = 0

        for b in bot_rules:
            shared = policy_vars[p.id] & bot_vars[b.id]
            score = _pair_score(policy_vars[p.id], bot_vars[b.id], p, b)
            topic_only = score >= 5 and _topic_overlap(p.topic_hint, b.topic_hint)
            if (shared or topic_only) and score > best_score:
                best_score = score
                best_bot = b
                best_shared = shared

        if best_bot is not None:
            pairs.append(RulePair(policy_rule=p, bot_rule=best_bot, shared_variables=best_shared))
            matched_policy_ids.add(p.id)
            matched_bot_ids.add(best_bot.id)

    for p in policy_rules:
        if p.id not in matched_policy_ids:
            pairs.append(RulePair(policy_rule=p, bot_rule=None, shared_variables=set()))

    for b in bot_rules:
        if b.id not in matched_bot_ids:
            pairs.append(RulePair(policy_rule=None, bot_rule=b, shared_variables=set()))

    return pairs
