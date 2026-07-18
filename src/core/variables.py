"""
src/core/variables.py

A tiny typed-variable registry shared by Stage 3 (translate_z3) and Stage 7
(live fact extraction), so both stages agree on what type a variable name
resolves to without either one hardcoding domain-specific variable lists.

Design: types are *inferred and cached* the first time a variable name is
seen during translation, not pre-declared per company. This is what keeps
the registry generic - "days_since_delivery" becomes known as Int the first
time some rule uses it arithmetically; a brand-new company with totally
different variable names works with zero changes here.

CHANGE LOG:
  - Added `is_solver_resolvable(name)` as a convenience wrapper so Stage 8/9
    can ask "will the solver ever be able to use this variable" without
    importing z3_engine directly in every caller. No behavior change to
    existing methods.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Literal

VarType = Literal["Int", "Real", "Bool", "Str"]

_BOOL_LITERAL_RE = re.compile(r"^(true|false)$", re.IGNORECASE)
_NUMBER_RE = re.compile(r"^-?\d+(\.\d+)?$")


class VariableRegistry:
    """Per-company registry, persisted to disk so re-running the pipeline on
    the same company is deterministic and so Stage 7 (live) can read the
    same types Stage 3 (audit) inferred, without re-deriving them."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._types: Dict[str, VarType] = {}
        if self.path.exists():
            self._types = json.loads(self.path.read_text())

    def get(self, name: str) -> VarType | None:
        return self._types.get(name)

    def declare(self, name: str, vtype: VarType) -> None:
        existing = self._types.get(name)
        if existing and existing != vtype:
            # Don't silently overwrite a type conflict - that's exactly the
            # kind of ambiguity Stage 3 is supposed to flag, not paper over.
            raise ValueError(
                f"Variable '{name}' previously inferred as {existing}, "
                f"now seen as {vtype}. Flag for human review rather than "
                f"guessing which is correct."
            )
        self._types[name] = vtype

    def infer_literal_type(self, literal: str) -> VarType:
        literal = literal.strip()
        if _BOOL_LITERAL_RE.match(literal):
            return "Bool"
        if _NUMBER_RE.match(literal):
            return "Real" if "." in literal else "Int"
        return "Str"

    def is_solver_resolvable(self, name: str) -> bool:
        """True if this variable's declared type can be used by the Z3
        sandboxed compiler (Int/Real/Bool). False for unknown/Str types.

        Thin wrapper around z3_engine.variable_is_solver_resolvable so
        Stage 8/9 callers don't need to import z3 machinery directly.
        """
        from src.core.z3_engine import variable_is_solver_resolvable
        return variable_is_solver_resolvable(self.get(name))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._types, indent=2, sort_keys=True))