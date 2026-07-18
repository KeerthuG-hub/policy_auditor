"""Candidate matching for rules from two policy versions.

CHANGE LOG (fix for live-chat clarify-loop bug):
  - extract_variable_names previously only filtered out a small hardcoded
    stopword list ({"and","or","not","true","false","if","then"}) that
    did NOT include the Z3 helper function names used in compiled
    conditions (Implies, Distinct, Sum, Product, etc — see
    z3_engine._Z3_SAFE_NAMES). A condition using e.g. Implies(...) would
    have "Implies" extracted as if it were a customer-fact variable name.
    Since no fact extraction will ever produce a fact literally named
    "Implies", any rule using that helper could never be marked complete
    by Stage 8 — the bot would ask for it forever and eventually hand off,
    with no indication of why. The stopword set now matches
    z3_engine._Z3_SAFE_NAMES exactly so both modules agree on what counts
    as "a real variable" vs "a Z3 language keyword".

  - (new) extract_variable_names also stripped quoted string literals
    before tokenizing. A condition comparing against an enum-style
    literal — e.g. item_condition == "unused", packaging_status ==
    "original", item_tag == "Final Sale" — was having the WORDS INSIDE
    the quotes ("unused", "original", "Final", "Sale", ...) extracted as
    if each were its own separate variable name. Those aren't variables
    at all (nothing will ever supply a customer fact named "unused"),
    so any rule using a quoted enum comparison could never satisfy
    Stage 2's evidence-grounding check (extract_rules.py, which reuses
    this function) and was being silently dropped from the live-chat
    rule set entirely. Same category of bug as the Z3-keyword fix above
    — the fix is to exclude literal-only tokens the same way Z3 keyword
    tokens are excluded.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Set

from src.core.schema import Rule

_VAR_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Matches a double- or single-quoted string literal so its contents can be
# stripped before tokenizing — enum-style comparison values (e.g. "unused",
# "Final Sale", "3PM EST") must never be mistaken for variable names.
_QUOTED_LITERAL_RE = re.compile(r'"[^"]*"|\'[^\']*\'')

# Keep in sync with z3_engine._Z3_SAFE_NAMES — anything usable as a bare
# identifier inside a compiled Z3 condition/action that ISN'T a customer
# fact must be excluded here, or it gets mistaken for a required variable
# that can never be supplied.
_STOPWORDS = {
    "and", "or", "not", "implies", "if", "true", "false", "then",
    "distinct", "sum", "product",
}


def extract_variable_names(condition_or_action: str) -> Set[str]:
    text_without_literals = _QUOTED_LITERAL_RE.sub(" ", condition_or_action)
    return {
        token for token in _VAR_RE.findall(text_without_literals)
        if token.lower() not in _STOPWORDS
    }


def _topic_overlap(left: Optional[str], right: Optional[str]) -> bool:
    def normalise(value: Optional[str]) -> str:
        return re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")
    left, right = normalise(left), normalise(right)
    return bool(left and right and (left == right or left in right or right in left))


@dataclass
class RulePair:
    old_rule: Optional[Rule]
    new_rule: Optional[Rule]
    shared_variables: Set[str]


def match_versions(old_rules: List[Rule], new_rules: List[Rule]) -> List[RulePair]:
    """Greedily match rules by shared variables and topic; retain additions/removals."""
    pairs: List[RulePair] = []
    matched_new_ids: Set[str] = set()

    for old in old_rules:
        old_vars = extract_variable_names(f"{old.condition} {old.action}")
        best: Optional[Rule] = None
        best_shared: Set[str] = set()
        best_score = 0
        for new in new_rules:
            shared = old_vars & extract_variable_names(f"{new.condition} {new.action}")
            score = len(shared) * 10 + (5 if _topic_overlap(old.topic_hint, new.topic_hint) else 0)
            if (shared or _topic_overlap(old.topic_hint, new.topic_hint)) and score > best_score:
                best, best_shared, best_score = new, shared, score
        pairs.append(RulePair(old_rule=old, new_rule=best, shared_variables=best_shared))
        if best:
            matched_new_ids.add(best.id)

    for new in new_rules:
        if new.id not in matched_new_ids:
            pairs.append(RulePair(old_rule=None, new_rule=new, shared_variables=set()))
    return pairs