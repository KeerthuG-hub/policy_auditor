"""
src/audit/ingest.py  —  Stage 1

Reads a company's policy.md and bot_logic.txt, splits each into Chunks.
No file-format assumptions beyond "heading-like lines start sections."
Same function handles markdown (## headings) and the bot-logic pseudo-DSL
(RULE foo: lines).

Returns List[Chunk] with source tagged so later stages never have to
re-derive "is this a policy chunk or a bot chunk."
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List

from src.core.schema import Chunk, Source

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_HEADING_RE = re.compile(r"^#{1,4}\s+(.+)")          # markdown headings
_BOT_RULE_RE = re.compile(r"^RULE\s+(\w+)\s*:")       # bot DSL rule header
_COMPANY_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def validate_company_name(company: str) -> None:
    """
    Reject anything that isn't a plain folder-name-safe token before it
    ever reaches a Path join. Every API route that accepts a `company`
    string from a request must call this first — it's the one thing
    standing between a user-supplied string and `data/<company>/...` on
    disk (e.g. company="../../etc" would otherwise walk the filesystem).
    """
    if not company or not _COMPANY_NAME_RE.match(company):
        raise ValueError(
            f"Invalid company name: {company!r}. Only letters, digits, "
            f"underscores, and hyphens are allowed."
        )


def _split_by_headings(text: str, source: Source) -> List[Chunk]:
    """Split text at heading-like lines. Works for both markdown policy docs
    and any text that uses line-level section markers."""
    lines = text.split("\n")
    chunks: List[Chunk] = []
    current_heading = "(preamble)"
    current_lines: List[str] = []
    order = 0

    def _flush():
        nonlocal order
        body = "\n".join(current_lines).strip()
        if body:
            chunks.append(Chunk(
                heading=current_heading,
                text=body,
                order=order,
                source=source,
            ))
            order += 1

    for line in lines:
        md_match = _HEADING_RE.match(line)
        rule_match = _BOT_RULE_RE.match(line)

        if md_match:
            _flush()
            current_heading = md_match.group(1).strip()
            current_lines = []
        elif rule_match:
            _flush()
            current_heading = f"RULE:{rule_match.group(1)}"
            current_lines = [line]
        else:
            current_lines.append(line)

    _flush()
    return chunks


def ingest(company: str, data_dir: str | Path | None = None) -> List[Chunk]:
    """
    Ingest all documents for *company*, return a flat list of Chunks
    (policy chunks first, then bot chunks, each internally ordered).

    Args:
        company:  folder name under data/ (e.g. "meridian_goods").
        data_dir: override for the data/ root (testing).

    Raises ValueError for a malformed company name (before any filesystem
    access happens), FileNotFoundError if a validly-named company folder
    doesn't exist.
    """
    validate_company_name(company)

    base = Path(data_dir) if data_dir else _REPO_ROOT / "data"
    company_dir = base / company

    if not company_dir.is_dir():
        raise FileNotFoundError(
            f"Company directory not found: {company_dir}. "
            f"Available: {[d.name for d in base.iterdir() if d.is_dir()]}"
        )

    chunks: List[Chunk] = []

    policy_path = company_dir / "policy.md"
    if policy_path.exists():
        chunks.extend(_split_by_headings(policy_path.read_text("utf-8"), Source.POLICY))

    bot_path = company_dir / "bot_logic.txt"
    if bot_path.exists():
        chunks.extend(_split_by_headings(bot_path.read_text("utf-8"), Source.BOT))

    if not chunks:
        raise FileNotFoundError(
            f"No policy.md or bot_logic.txt found in {company_dir}"
        )

    return chunks


def ingest_company(company: str, data_dir: str | Path | None = None) -> dict:
    """
    Convenience wrapper returning chunks split by source as a dict —
    kept for callers/tests that want {"policy_chunks": [...], "bot_chunks": [...]}
    instead of a flat list.
    """
    chunks = ingest(company, data_dir=data_dir)
    return {
        "policy_chunks": [c for c in chunks if c.source == Source.POLICY],
        "bot_chunks": [c for c in chunks if c.source == Source.BOT],
    }