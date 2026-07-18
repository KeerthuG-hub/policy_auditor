"""
src/live/retrieval.py

Tiny keyword-overlap retrieval over Stage-1 Chunks. Used by Stage 10's
standard lane so the LLM answers grounded in real policy/bot text instead
of free-associating. Not semantic search — a POC-grade token-overlap
scorer is enough for the demo companies' small corpora, and isolated here
so it's swappable for embeddings later.
"""
from __future__ import annotations

import re
from typing import List

from src.core.schema import Chunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "is", "are", "do", "does", "can", "could", "i", "my",
    "to", "of", "for", "in", "on", "and", "or", "it", "this", "that", "was",
    "you", "your", "me", "please", "have", "has", "if", "what", "how", "will",
}


def _tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 2}


def top_relevant_chunks(chunks: List[Chunk], query: str, k: int = 3) -> List[Chunk]:
    """Return the k chunks with the highest token overlap with query."""
    q_tokens = _tokens(query)
    if not q_tokens:
        return chunks[:k]

    scored = []
    for c in chunks:
        overlap = len(q_tokens & _tokens(c.heading + " " + c.text))
        if overlap:
            scored.append((overlap, c))

    if not scored:
        return chunks[:k]
    scored.sort(key=lambda pair: -pair[0])
    return [c for _, c in scored[:k]]