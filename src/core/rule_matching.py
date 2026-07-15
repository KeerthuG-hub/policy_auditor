"""
src/core/rule_matching.py

Pairs policy rules with bot rules that appear to address the "same" topic,
so Stage 4 (solve.py) knows which pairs to ask Z3 about.

v1 approach (per spec section 7, flagged as the loosest-specified part of
the design): match on overlapping variable names extracted from each rule's
condition/action strings. Two rules are "candidate pairs" if they share at
least one variable name. This is intentionally simple and intentionally
isolated in its own file - revisit here first if real data shows it's too
loose (unrelated rules sharing a generic variable like "customer_tier") or
too strict (same topic, no shared variable name because of paraphrasing).

No LLM here. No domain nouns. Pure string/set logic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from src.core.schema import Rule, Source

_VAR_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Words that show up in almost every condition string and would otherwise
# cause false-positive matches between unrelated rules if treated as
# "shared variables." This is a structural stopword list (logical operators
# and literals), not a domain list - it never grows to include a company's
# vocabulary.
_STOPWORDS = {
    "and", "or", "not", "true", "false", "if", "then",
}


def extract_variable_names(condition_or_action: str) -> Set[str]:
    tokens = _VAR_RE.findall(condition_or_action)
    return {t for t in tokens if t.lower() not in _STOPWORDS and not t.isdigit()}


@dataclass
class RulePair:
    policy_rule: Optional[Rule]
    bot_rule: Optional[Rule]
    shared_variables: Set[str]


def match_rules(rules: List[Rule]) -> List[RulePair]:
    """Returns candidate pairs (policy, bot) plus policy-only and bot-only
    rules (which Stage 4 will later classify as Stale/Orphaned respectively
    if no match exists)."""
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

    for p in policy_rules:
        for b in bot_rules:
            shared = policy_vars[p.id] & bot_vars[b.id]
            if shared:
                pairs.append(RulePair(policy_rule=p, bot_rule=b, shared_variables=shared))
                matched_policy_ids.add(p.id)
                matched_bot_ids.add(b.id)

    # Policy rules with no matching bot rule at all -> candidate Stale
    # (policy exists, bot never implements/updated it).
    for p in policy_rules:
        if p.id not in matched_policy_ids:
            pairs.append(RulePair(policy_rule=p, bot_rule=None, shared_variables=set()))

    # Bot rules with no matching policy rule at all -> candidate Orphaned.
    for b in bot_rules:
        if b.id not in matched_bot_ids:
            pairs.append(RulePair(policy_rule=None, bot_rule=b, shared_variables=set()))

    return pairs