"""
src/cli/run_audit.py  —  CLI entry point

Runs the full Stages 1–6 audit pipeline from the command line.
Proves genericity: same code, different --company flag, zero src/ diffs.

    python -m src.cli.run_audit --company meridian_goods
    python -m src.cli.run_audit --company northwind_travel --format html
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Ensure project root is on sys.path for `python -m` invocation
_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.audit.classify import classify, summary_counts
from src.audit.extract_rules import extract_rules
from src.audit.ingest import ingest
from src.audit.report import render_html, render_markdown
from src.audit.solve import solve
from src.audit.translate_z3 import translate_rules
from src.core.rule_matching import match_rules
from src.core.variables import VariableRegistry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-30s | %(levelname)-5s | %(message)s",
)
logger = logging.getLogger(__name__)


def run(company: str, output_format: str = "markdown") -> None:
    """Execute the full audit pipeline."""
    print(f"\n{'═' * 60}")
    print(f"  Policy-Verified Chatbot Auditor")
    print(f"  Company: {company}")
    print(f"{'═' * 60}\n")

    # Stage 1
    print("📥 Stage 1: Ingesting documents...")
    chunks = ingest(company)
    policy_count = sum(1 for c in chunks if c.source.value == "policy")
    bot_count = sum(1 for c in chunks if c.source.value == "bot")
    print(f"   → {policy_count} policy chunks, {bot_count} bot chunks\n")

    # Stage 2
    print("📋 Stage 2: Extracting rules...")
    rules = extract_rules(chunks)
    p_rules = [r for r in rules if r.source.value == "policy"]
    b_rules = [r for r in rules if r.source.value == "bot"]
    print(f"   → {len(p_rules)} policy rules, {len(b_rules)} bot rules\n")

    # Stage 3
    print("🔬 Stage 3: Translating to Z3...")
    registry_path = _ROOT / "data" / company / "variables.json"
    registry = VariableRegistry(registry_path)
    translated = translate_rules(rules, company, registry)
    ok = sum(1 for t in translated if t.status.value == "ok")
    print(f"   → {ok}/{len(translated)} translated successfully\n")

    # Stage 4
    print("🔗 Stage 4: Matching rules & solving...")
    pairs = match_rules(rules)
    findings = solve(pairs, translated)
    print(f"   → {len(pairs)} pairs, {len(findings)} findings\n")

    # Stage 5
    print("🏷️  Stage 5: Classifying findings...")
    findings = classify(findings)
    counts = summary_counts(findings)
    for status, count in counts.items():
        print(f"   → {status}: {count}")
    print()

    # Stage 6
    print("📝 Stage 6: Rendering report...")
    if output_format == "html":
        report = render_html(findings, company)
        out_path = _ROOT / f"audit_report_{company}.html"
    else:
        report = render_markdown(findings, company)
        out_path = _ROOT / f"audit_report_{company}.md"

    out_path.write_text(report)
    print(f"   → Saved to {out_path}\n")

    print(f"{'═' * 60}")
    print(f"  ✅ Audit complete — {len(findings)} finding(s)")
    print(f"{'═' * 60}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a policy audit on a company's chatbot logic.",
    )
    parser.add_argument(
        "--company", type=str, default="meridian_goods",
        help="Company folder name under data/ (default: meridian_goods)",
    )
    parser.add_argument(
        "--format", type=str, choices=["markdown", "html"], default="markdown",
        help="Output format (default: markdown)",
    )
    args = parser.parse_args()
    run(args.company, args.format)


if __name__ == "__main__":
    main()
