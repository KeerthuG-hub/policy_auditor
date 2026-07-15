"""
src/audit/report.py  —  Stage 6

Renders sorted findings to markdown (default) or HTML. Each finding block
shows: policy rule text, bot rule text, classification, counterexample
values (if any). Callable standalone from the CLI.
"""
from __future__ import annotations

import html as html_lib
from datetime import datetime, timezone
from typing import List

from src.core.schema import Finding, FindingStatus


_STATUS_ICON = {
    FindingStatus.CONTRADICTION: "⛔",
    FindingStatus.STALE: "⚠️",
    FindingStatus.ORPHANED: "⚪",
    FindingStatus.MATCH: "✅",
}

_STATUS_COLOR = {
    FindingStatus.CONTRADICTION: "#dc2626",
    FindingStatus.STALE: "#ea580c",
    FindingStatus.ORPHANED: "#6b7280",
    FindingStatus.MATCH: "#22c55e",
}


def _counterexample_md(cx: dict) -> str:
    if not cx:
        return ""
    lines = ["", "| Variable | Value |", "|----------|-------|"]
    for k, v in cx.items():
        lines.append(f"| `{k}` | `{v}` |")
    return "\n".join(lines)


def render_markdown(findings: List[Finding], company: str) -> str:
    """Render findings as a markdown report."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# Audit Report — {company}",
        f"*Generated: {now}*",
        "",
        "## Summary",
        "",
    ]

    # Counts
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.status.value] = counts.get(f.status.value, 0) + 1
    for status in [FindingStatus.CONTRADICTION, FindingStatus.STALE, FindingStatus.ORPHANED, FindingStatus.MATCH]:
        icon = _STATUS_ICON[status]
        count = counts.get(status.value, 0)
        lines.append(f"- {icon} **{status.value}**: {count}")

    lines.extend(["", "---", "", "## Findings", ""])

    for f in findings:
        icon = _STATUS_ICON.get(f.status, "")
        lines.append(f"### {icon} {f.status.value}")
        lines.append("")

        if f.policy_rule:
            lines.append(f"**Policy rule** `{f.policy_rule.id}`: {f.policy_rule.raw_text or f.policy_rule.condition}")
        if f.bot_rule:
            lines.append(f"**Bot rule** `{f.bot_rule.id}`: {f.bot_rule.raw_text or f.bot_rule.condition}")

        lines.append("")
        if f.detail:
            lines.append(f.detail)

        if f.counterexample:
            lines.append(_counterexample_md(f.counterexample))

        lines.extend(["", "---", ""])

    return "\n".join(lines)


def render_html(findings: List[Finding], company: str) -> str:
    """Render findings as styled HTML."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    cards = ""
    for f in findings:
        color = _STATUS_COLOR.get(f.status, "#6b7280")
        icon = _STATUS_ICON.get(f.status, "")
        policy_text = html_lib.escape(f.policy_rule.raw_text or f.policy_rule.condition) if f.policy_rule else "—"
        bot_text = html_lib.escape(f.bot_rule.raw_text or f.bot_rule.condition) if f.bot_rule else "—"

        cx_html = ""
        if f.counterexample:
            rows = "".join(
                f"<tr><td><code>{html_lib.escape(str(k))}</code></td>"
                f"<td><code>{html_lib.escape(str(v))}</code></td></tr>"
                for k, v in f.counterexample.items()
            )
            cx_html = f'<table><tr><th>Variable</th><th>Value</th></tr>{rows}</table>'

        cards += f"""
        <div class="finding" style="border-left:4px solid {color};">
          <div class="finding-header">
            <span class="finding-status" style="background:{color};">{icon} {f.status.value}</span>
          </div>
          <p><strong>Policy:</strong> {policy_text}</p>
          <p><strong>Bot:</strong> {bot_text}</p>
          <p class="detail">{html_lib.escape(f.detail)}</p>
          {cx_html}
        </div>"""

    # Count summary
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.status.value] = counts.get(f.status.value, 0) + 1

    summary_items = " ".join(
        f'<span class="stat">{_STATUS_ICON.get(s, "")} {s.value}: <strong>{counts.get(s.value, 0)}</strong></span>'
        for s in [FindingStatus.CONTRADICTION, FindingStatus.STALE, FindingStatus.ORPHANED, FindingStatus.MATCH]
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Audit Report — {html_lib.escape(company)}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:'Inter',system-ui,sans-serif;background:#0a0e1a;color:#e2e8f0;padding:2rem}}
h1{{color:#f8fafc;margin-bottom:.25rem}}
.meta{{color:#94a3b8;margin-bottom:1.5rem;font-size:.85rem}}
.summary{{background:#1e293b;border-radius:12px;padding:1.25rem;margin-bottom:2rem;display:flex;gap:2rem;flex-wrap:wrap}}
.stat{{font-size:.9rem}}
.finding{{background:#1e293b;border-radius:8px;padding:1.25rem;margin-bottom:1rem}}
.finding-header{{margin-bottom:.75rem}}
.finding-status{{color:#fff;padding:3px 10px;border-radius:4px;font-size:.75rem;font-weight:700}}
.detail{{color:#94a3b8;font-size:.85rem;margin-top:.5rem}}
table{{width:100%;margin-top:.75rem;border-collapse:collapse;font-size:.8rem}}
th,td{{text-align:left;padding:6px 10px;border-bottom:1px solid #334155}}
th{{color:#94a3b8;text-transform:uppercase;font-size:.7rem}}
code{{background:#334155;padding:2px 6px;border-radius:4px;font-size:.8em}}
</style></head><body>
<h1>Audit Report — {html_lib.escape(company)}</h1>
<p class="meta">Generated: {now}</p>
<div class="summary">{summary_items}</div>
{cards}
</body></html>"""
