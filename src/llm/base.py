"""
src/llm/base.py

The one interface every provider adapter implements. Nothing outside
src/llm/ should ever import groq's SDK or call requests.post() against an
Ollama host directly - everyone else calls src.llm.client.call_llm(),
which resolves to whichever adapter is configured.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    def complete(self, system: str, user: str, temperature: float, max_tokens: int) -> str:
        """Returns the model's text response for a single-turn completion."""
        raise NotImplementedError

    @abstractmethod
    def name(self) -> str:
        """Short identifier used in cache metadata and error messages."""
        raise NotImplementedError


class ProviderUnavailable(RuntimeError):
    """Raised when a provider is configured but not actually reachable
    (missing API key, Ollama not running, etc). Callers should treat this
    the same way Stage 3 treats a translation failure: surface it, route to
    a human/queue, never silently fabricate a response."""