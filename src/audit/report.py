"""Customer-facing policy-version comparison reports."""
from __future__ import annotations

import html
from typing import List

from src.core.schema import Finding


def render_markdown(findings: List[Finding], company: str) -> str:
    lines = [f"# Policy comparison — {company}", ""]
    for finding in findings:
        lines.extend([f"## {finding.status.value}", ""])
        if finding.old_rule:
            lines.append(f"**Earlier policy:** {finding.old_rule.raw_text or finding.old_rule.condition}")
        if finding.new_rule:
            lines.append(f"**Current policy:** {finding.new_rule.raw_text or finding.new_rule.condition}")
        lines.extend(["", finding.detail, ""])
        if finding.counterexample:
            lines.extend(["| Scenario | Value |", "|---|---|"] + [f"| {key} | {value} |" for key, value in finding.counterexample.items()] + [""])
    return "\n".join(lines)


def render_html(findings: List[Finding], company: str) -> str:
    cards = "".join(
        f"<article><h2>{html.escape(f.status.value)}</h2>"
        f"<p><strong>Earlier policy:</strong> {html.escape(f.old_rule.raw_text if f.old_rule else '—')}</p>"
        f"<p><strong>Current policy:</strong> {html.escape(f.new_rule.raw_text if f.new_rule else '—')}</p>"
        f"<p>{html.escape(f.detail)}</p></article>"
        for f in findings
    )
    return f"<!doctype html><html><body><h1>Policy comparison — {html.escape(company)}</h1>{cards}</body></html>"
