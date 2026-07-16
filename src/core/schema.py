"""
src/core/schema.py

Shared types for both pipelines. `src/audit/*` and `src/live/*` are only
allowed to share state through this module (plus rule_matching.py and
variables.py, also in src/core/). That boundary is deliberate: it's what
keeps a bug or a shortcut in one pipeline from silently leaking into the
other's trust guarantees.

Nothing in this file contains a domain noun. It only knows about rules,
conditions, findings, and facts as structural concepts.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Source(str, Enum):
    POLICY = "policy"
    BOT = "bot"


@dataclass
class Chunk:
    """Output of Stage 1 (ingestion)."""
    heading: str
    text: str
    order: int
    source: Source


@dataclass
class Rule:
    """Output of Stage 2 (atomic rule extraction)."""
    id: str
    source: Source
    raw_text: str
    condition: str          # e.g. "days_since_delivery <= 30 AND item_used == false"
    action: str              # e.g. "refund_eligible == true"
    topic_hint: Optional[str] = None   # loose grouping key for Stage 4 matching


class TranslationStatus(str, Enum):
    OK = "ok"
    TRANSLATION_FAILED = "translation_failed"


@dataclass
class TranslatedRule:
    """Output of Stage 3 (NL -> Z3 translation). Holds the compiled Z3
    expression indirectly: `condition_expr`/`action_expr` are opaque to
    everything outside src/audit/translate_z3.py and src/audit/solve.py,
    which are the only modules allowed to import z3 directly."""
    rule: Rule
    status: TranslationStatus
    condition_expr: Any = None   # z3.BoolRef, or None if failed
    action_expr: Any = None      # z3.BoolRef, or None if failed
    condition_z3: str = ""       # original Z3 string for recompilation
    action_z3: str = ""          # original Z3 string for recompilation
    variables: Dict[str, str] = field(default_factory=dict)  # name -> type
    failure_reason: Optional[str] = None


class FindingStatus(str, Enum):
    MATCH = "Match"
    CONTRADICTION = "Contradiction"
    STALE = "Stale"
    ORPHANED = "Orphaned"


@dataclass
class Finding:
    """Output of Stage 4 (solver check), after Stage 5 sorts/dedupes them."""
    policy_rule: Optional[Rule]
    bot_rule: Optional[Rule]
    status: FindingStatus
    counterexample: Optional[Dict[str, Any]] = None
    detail: str = ""

    @property
    def severity_rank(self) -> int:
        # Lower = surfaces first. Deterministic, not LLM-decided (Stage 5).
        return {
            FindingStatus.CONTRADICTION: 0,
            FindingStatus.STALE: 1,
            FindingStatus.ORPHANED: 2,
            FindingStatus.MATCH: 3,
        }[self.status]


@dataclass
class Fact:
    """A single extracted customer-situation fact (Stage 7)."""
    name: str
    value: Any
    raw_span: Optional[str] = None   # what in the message implied this, for debugging


@dataclass
class FactSet:
    facts: Dict[str, Any] = field(default_factory=dict)
    missing_required: List[str] = field(default_factory=list)

    def is_complete(self, required: List[str]) -> bool:
        return all(r in self.facts for r in required)


class Lane(str, Enum):
    VERIFIED = "verified"
    STANDARD = "standard"
    HANDOFF = "handoff"


@dataclass
class ChatTurn:
    session_id: str
    role: str            # "customer" | "assistant"
    text: str
    lane: Optional[Lane] = None
    trust_verified: bool = False
    counterexample: Optional[Dict[str, Any]] = None
    timestamp: float = field(default_factory=time.time)