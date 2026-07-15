"""
src/llm/ollama_provider.py

Ollama adapter. Talks to a local Ollama server's /api/chat endpoint. No API
key, no internet dependency - this is the fallback for offline demo
environments, or for anyone who wants zero marginal cost per call.

Requires the user to have `ollama serve` running and the target model
pulled (e.g. `ollama pull llama3.1:8b`) before this will work. Weaker/slower
than Groq's hosted models depending on what's pulled locally, which is
exactly why it's the fallback rather than the default.
"""
from __future__ import annotations

import os

import requests

from src.llm.base import LLMProvider, ProviderUnavailable


class OllamaProvider(LLMProvider):
    def __init__(self, host: str | None = None, model: str | None = None):
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.model = model or os.environ.get("OLLAMA_MODEL", "llama3.1:8b")

    def name(self) -> str:
        return f"ollama:{self.model}"

    def complete(self, system: str, user: str, temperature: float, max_tokens: int) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        try:
            resp = requests.post(f"{self.host}/api/chat", json=payload, timeout=120)
        except requests.exceptions.ConnectionError as e:
            raise ProviderUnavailable(
                f"Could not reach Ollama at {self.host}. Is `ollama serve` running "
                f"and is '{self.model}' pulled? (ollama pull {self.model})"
            ) from e

        if resp.status_code != 200:
            raise ProviderUnavailable(f"Ollama returned {resp.status_code}: {resp.text[:500]}")

        data = resp.json()
        return data.get("message", {}).get("content", "")