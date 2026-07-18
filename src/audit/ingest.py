"""
src/audit/ingest.py  —  Stage 1

Reads immutable, versioned policy files and splits each into sections.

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
        if md_match:
            _flush()
            current_heading = md_match.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)

    _flush()
    return chunks


def load_versions(company: str, data_dir: str | Path | None = None) -> dict:
    """Load the version timeline for a company."""
    import json
    validate_company_name(company)
    base = Path(data_dir) if data_dir else _REPO_ROOT / "data"
    path = base / company / "versions.json"
    if not path.exists():
        raise FileNotFoundError(f"Version history not found: {path}")
    return json.loads(path.read_text("utf-8"))


def ingest_version(company: str, version_id: str, data_dir: str | Path | None = None) -> List[Chunk]:
    """Read a single immutable policy file from policies/<version_id>.md."""
    validate_company_name(company)
    if not re.fullmatch(r"v[1-9][0-9]*", version_id):
        raise ValueError(f"Invalid version id: {version_id!r}")
    base = Path(data_dir) if data_dir else _REPO_ROOT / "data"
    policy_path = base / company / "policies" / f"{version_id}.md"
    if not policy_path.exists():
        raise FileNotFoundError(f"Policy version not found: {policy_path}")
    chunks = _split_by_headings(policy_path.read_text("utf-8"), Source.POLICY)
    for chunk in chunks:
        chunk.version_id = version_id
    return chunks


def ingest(company: str, data_dir: str | Path | None = None) -> List[Chunk]:
    """
    Ingest the company’s current policy version.

    Args:
        company:  folder name under data/ (e.g. "meridian_goods").
        data_dir: override for the data/ root (testing).

    Raises ValueError for a malformed company name (before any filesystem
    access happens), FileNotFoundError if a validly-named company folder
    doesn't exist.
    """
    validate_company_name(company)

    base = Path(data_dir) if data_dir else _REPO_ROOT / "data"
    current = load_versions(company, base).get("current")
    if not current:
        return []
    return ingest_version(company, current, base)


def ingest_company(company: str, data_dir: str | Path | None = None) -> dict:
    """
    Convenience wrapper returning the current policy chunks.
    """
    chunks = ingest(company, data_dir=data_dir)
    return {
        "policy_chunks": chunks,
    }
