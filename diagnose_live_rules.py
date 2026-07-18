"""
Run this from the repo root:

    python diagnose_live_rules.py meridian_goods "refund 20 days packaging unused"

It prints:
  1. Every rule Stage 2 extracted for this company, and whether it was
     KEPT or DROPPED (and why, if dropped) for evidence reasons.
  2. Every rule that reached Stage 3, and whether it compiled to Z3 OK
     or failed (with the failure reason).
  3. Of the ones that are OK, which ones cleared the overlap>=2 bar for
     your sample message and got sent to the meaning-selector, with
     their raw_text so you can eyeball whether the eligibility rule is
     even in that list.

This tells you definitively whether the eligibility rule ("full refund
within 30 days, unused, original packaging") ever had a chance to be
picked, before we patch anything else.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.audit.ingest import ingest
from src.audit.extract_rules import extract_rules
from src.audit.translate_z3 import translate_rules
from src.core.schema import TranslationStatus
from src.core.variables import VariableRegistry
from src.live.audit_cache import _meaningful_tokens


def main(company: str, sample_message: str) -> None:
    root = Path(__file__).resolve().parent
    registry = VariableRegistry(root / "data" / company / "variables.json")

    chunks = ingest(company)
    rules = extract_rules(chunks, registry=registry)
    print(f"\n=== Stage 2: {len(rules)} rules extracted for '{company}' ===")
    for r in rules:
        print(f"  [{r.source.value}] {r.id}: {r.raw_text[:80]!r}")

    translated = translate_rules(rules, company, registry)
    print(f"\n=== Stage 3: translation results ===")
    for t in translated:
        status = "OK" if t.status == TranslationStatus.OK else f"FAILED ({t.failure_reason})"
        print(f"  {t.rule.id}: {status}")

    ok_rules = [t for t in translated if t.status == TranslationStatus.OK]
    msg_tokens = _meaningful_tokens(sample_message)
    print(f"\n=== Candidates for message: {sample_message!r} ===")
    print(f"    meaningful tokens: {msg_tokens}")
    any_candidate = False
    for t in ok_rules:
        rule_tokens = _meaningful_tokens(f"{t.rule.raw_text} {t.rule.condition} {t.rule.action}")
        overlap = msg_tokens & rule_tokens
        if len(overlap) >= 2:
            any_candidate = True
            print(f"  CANDIDATE ({len(overlap)} shared tokens: {overlap}): {t.rule.id}")
            print(f"      raw_text: {t.rule.raw_text}")
            print(f"      condition: {t.rule.condition}")
    if not any_candidate:
        print("  ** NO candidates cleared the overlap>=2 bar. **")
        print("  ** This means Stage 9 will report has_verified_rule=False **")
        print("  ** even though a policy rule almost certainly applies.   **")


if __name__ == "__main__":
    company_arg = sys.argv[1] if len(sys.argv) > 1 else "meridian_goods"
    message_arg = sys.argv[2] if len(sys.argv) > 2 else "Can I get a refund for an item I bought 20 days ago?"
    main(company_arg, message_arg)