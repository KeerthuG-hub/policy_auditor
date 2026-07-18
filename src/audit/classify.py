"""Deterministic ordering and counting for policy-version findings."""
from __future__ import annotations

from typing import List

from src.core.schema import Finding


def classify(findings: List[Finding]) -> List[Finding]:
    seen: dict[tuple[str | None, str | None], Finding] = {}
    for finding in findings:
        key = (
            finding.old_rule.id if finding.old_rule else None,
            finding.new_rule.id if finding.new_rule else None,
        )
        existing = seen.get(key)
        if existing is None or finding.severity_rank < existing.severity_rank:
            seen[key] = finding
    return sorted(seen.values(), key=lambda finding: finding.severity_rank)


def summary_counts(findings: List[Finding]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for finding in findings:
        counts[finding.status.value] = counts.get(finding.status.value, 0) + 1
    return counts
