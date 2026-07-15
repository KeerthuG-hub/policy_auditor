"""
src/audit/classify.py  —  Stage 5

Pure deterministic Python: severity ordering, dedup, sort. No LLM import.
The import statement itself is the guarantee.

Severity ordering: Contradiction > Stale > Orphaned > Match.
This uses the Finding.severity_rank property defined in schema.py.
"""
from __future__ import annotations

from typing import List

from src.core.schema import Finding, FindingStatus


def classify(findings: List[Finding]) -> List[Finding]:
    """
    Stage 5: sort and deduplicate findings.

    1. Dedup: if the same (policy_rule.id, bot_rule.id) pair appears more
       than once (possible if rule_matching creates overlapping pairs),
       keep only the highest-severity one.
    2. Sort: Contradiction first, then Stale, Orphaned, Match.

    No LLM calls. No heuristics. Just deterministic ordering on the
    FindingStatus enum, using the severity_rank property.
    """
    # --- Dedup by (policy_id, bot_id) keeping worst severity ---
    seen: dict[tuple[str | None, str | None], Finding] = {}
    for f in findings:
        key = (
            f.policy_rule.id if f.policy_rule else None,
            f.bot_rule.id if f.bot_rule else None,
        )
        existing = seen.get(key)
        if existing is None or f.severity_rank < existing.severity_rank:
            seen[key] = f

    deduped = list(seen.values())

    # --- Sort by severity_rank (lower = surfaces first) ---
    deduped.sort(key=lambda f: f.severity_rank)

    return deduped


def summary_counts(findings: List[Finding]) -> dict[str, int]:
    """Return a dict of {status_name: count} for reporting."""
    counts: dict[str, int] = {}
    for f in findings:
        key = f.status.value
        counts[key] = counts.get(key, 0) + 1
    return counts
