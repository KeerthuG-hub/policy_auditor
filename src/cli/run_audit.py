"""Compare two immutable policy versions from the command line."""
from __future__ import annotations

import argparse
from pathlib import Path

from src.audit.classify import classify, summary_counts
from src.audit.diff_versions import compare_versions
from src.audit.extract_rules import extract_rules
from src.audit.ingest import ingest_version, load_versions
from src.audit.report import render_html, render_markdown
from src.audit.translate_z3 import translate_rules
from src.core.rule_matching import match_versions
from src.core.variables import VariableRegistry

_ROOT = Path(__file__).resolve().parent.parent.parent


def run(company: str, old_id: str, new_id: str, output_format: str = "markdown") -> None:
    registry = VariableRegistry(_ROOT / "data" / company / "variables.json")
    old_rules = extract_rules(ingest_version(company, old_id), registry=registry)
    old_translated = translate_rules(old_rules, company, registry)
    new_rules = extract_rules(ingest_version(company, new_id), registry=registry)
    new_translated = translate_rules(new_rules, company, registry)
    findings = classify(compare_versions(match_versions(old_rules, new_rules), old_translated + new_translated))
    report = render_html(findings, company) if output_format == "html" else render_markdown(findings, company)
    out_path = _ROOT / f"policy_comparison_{company}_{old_id}_{new_id}.{ 'html' if output_format == 'html' else 'md'}"
    out_path.write_text(report)
    print(summary_counts(findings))
    print(f"Saved to {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare two policy versions.")
    parser.add_argument("--company", default="meridian_goods")
    parser.add_argument("--old")
    parser.add_argument("--new")
    parser.add_argument("--format", choices=["markdown", "html"], default="markdown")
    args = parser.parse_args()
    versions = load_versions(args.company)
    old_id = args.old or versions["versions"][-2]["id"] if len(versions["versions"]) > 1 else versions["current"]
    run(args.company, old_id, args.new or versions["current"], args.format)


if __name__ == "__main__":
    main()
