"""
src/llm/client.py

The single entry point every stage uses to talk to an LLM. Resolves which
provider to use from LLM_PROVIDER (env), and wraps every call in a
content-addressed disk cache keyed on (system, user, temperature, provider
name). Same input -> same cached output, which gives the pipeline
deterministic, offline-replayable demo runs, and gives a reviewer a plain
JSON file per call to inspect (the "one reviewable translation" guarantee).

On a cache miss with no reachable provider: raise clearly, never fabricate.
This mirrors the spec's "never silently guess" rule for translation_failed
and extends it to every other LLM-backed stage.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Optional

import yaml

from src.llm.base import LLMProvider, ProviderUnavailable

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_SETTINGS_PATH = _REPO_ROOT / "config" / "settings.yaml"


def _load_settings() -> dict:
    if _SETTINGS_PATH.exists():
        return yaml.safe_load(_SETTINGS_PATH.read_text()) or {}
    return {}


_SETTINGS = _load_settings()
_CACHE_DIR = _REPO_ROOT / _SETTINGS.get("cache_dir", "cache")
_CACHE_DIR.mkdir(parents=True, exist_ok=True)

_provider_instance: Optional[LLMProvider] = None


def get_provider() -> LLMProvider:
    global _provider_instance
    if _provider_instance is not None:
        return _provider_instance

    which = os.environ.get("LLM_PROVIDER", "groq").lower()
    if which == "groq":
        from src.llm.groq_provider import GroqProvider
        _provider_instance = GroqProvider()
    elif which == "ollama":
        from src.llm.ollama_provider import OllamaProvider
        _provider_instance = OllamaProvider()
    else:
        raise ProviderUnavailable(
            f"Unknown LLM_PROVIDER '{which}'. Expected 'groq' or 'ollama'."
        )
    return _provider_instance


def _cache_key(system: str, user: str, temperature: float, provider_name: str) -> str:
    raw = json.dumps(
        {"system": system, "user": user, "temperature": temperature, "provider": provider_name},
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _cache_path(key: str) -> Path:
    return _CACHE_DIR / f"{key}.json"


def call_llm(
    system: str,
    user: str,
    stage: str = "default",
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    use_cache: bool = True,
) -> str:
    """
    `stage` is one of the keys in config/settings.yaml's temperature/max_tokens
    maps (e.g. "extract_rules", "translate_z3", "constrained_phrasing"). This
    is how per-stage tuning happens without touching Python.
    """
    if temperature is None:
        temperature = _SETTINGS.get("temperature", {}).get(stage, 0.0)
    if max_tokens is None:
        max_tokens = _SETTINGS.get("max_tokens", {}).get(stage, _SETTINGS.get("max_tokens", {}).get("default", 1500))

    provider = get_provider()
    key = _cache_key(system, user, temperature, provider.name())
    path = _cache_path(key)

    if use_cache and path.exists():
        return json.loads(path.read_text())["response"]

    try:
        text = provider.complete(system=system, user=user, temperature=temperature, max_tokens=max_tokens)
    except ProviderUnavailable:
        raise

    path.write_text(json.dumps({
        "system": system, "user": user, "temperature": temperature,
        "provider": provider.name(), "stage": stage, "response": text,
    }, indent=2))
    return text


def seed_cache(system: str, user: str, response: str, temperature: float, provider_name: str) -> str:
    """Pre-populate the cache with a response generated once (e.g. during
    development or by hand) so the pipeline can be demoed fully offline with
    no API key and no local Ollama server. This is exactly the same
    mechanism as a live cache write - it's on disk, in plain JSON, reviewable."""
    key = _cache_key(system, user, temperature, provider_name)
    path = _cache_path(key)
    path.write_text(json.dumps({
        "system": system, "user": user, "temperature": temperature,
        "provider": provider_name, "stage": "seeded", "response": response,
    }, indent=2))
    return key