"""
src/llm/groq_provider.py

Groq adapter. Groq's API is OpenAI-compatible, so this uses plain `requests`
against their chat completions endpoint rather than pulling in the full
`groq` SDK as a dependency - one less package to install for a POC, and
it's a small enough surface that raw HTTP is more transparent anyway.

Free tier note: Groq's free tier rate-limits fairly aggressively (requests
per minute varies by model). This adapter retries once on 429 with a short
sleep, then gives up loudly - it never silently drops a request.
"""
from __future__ import annotations

import os
import time

import requests

from src.llm.base import LLMProvider, ProviderUnavailable

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider(LLMProvider):
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or os.environ.get("GROQ_API_KEY")
        self.model = model or os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
        if not self.api_key:
            raise ProviderUnavailable(
                "GROQ_API_KEY is not set. Set it in .env, or switch "
                "LLM_PROVIDER=ollama in .env to use a local model instead."
            )

    def name(self) -> str:
        return f"groq:{self.model}"

    def complete(self, system: str, user: str, temperature: float, max_tokens: int) -> str:
        payload = {
            "model": self.model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for attempt in range(2):
            resp = requests.post(GROQ_API_URL, json=payload, headers=headers, timeout=60)
            if resp.status_code == 429 and attempt == 0:
                time.sleep(3)
                continue
            if resp.status_code != 200:
                raise ProviderUnavailable(
                    f"Groq API returned {resp.status_code}: {resp.text[:500]}"
                )
            data = resp.json()
            return data["choices"][0]["message"]["content"]

        raise ProviderUnavailable("Groq API rate-limited twice in a row; giving up.")