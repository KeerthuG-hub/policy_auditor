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
import threading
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
_provider_lock = threading.Lock()


def get_provider() -> LLMProvider:
    global _provider_instance
    if _provider_instance is not None:
        return _provider_instance

    with _provider_lock:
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


def _cache_key(system: str, user: str, temperature: float, provider_name: str | None = None) -> str:
    payload: dict = {"system": system, "user": user, "temperature": temperature}
    if provider_name is not None:
        payload["provider"] = provider_name
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _cache_path(key: str) -> Path:
    return _CACHE_DIR / f"{key}.json"


def _lookup_cached_response(
    system: str,
    user: str,
    temperature: float,
    cache_identity: str | None = None,
) -> Optional[str]:
    """Find a cached response without requiring a live LLM provider."""
    lookup_user = cache_identity if cache_identity is not None else user
    candidate_keys = [
        _cache_key(system, lookup_user, temperature),
        _cache_key(system, lookup_user, temperature, "groq"),
        _cache_key(system, lookup_user, temperature, "ollama"),
    ]

    for path in _CACHE_DIR.glob("*.json"):
        try:
            entry = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        entry_user = entry.get("cache_identity") or entry.get("user")
        if (
            entry.get("system") == system
            and entry_user == lookup_user
            and entry.get("temperature") == temperature
        ):
            response = entry.get("response")
            if isinstance(response, str):
                return response

    for key in candidate_keys:
        path = _cache_path(key)
        if path.exists():
            try:
                return json.loads(path.read_text())["response"]
            except (json.JSONDecodeError, KeyError, OSError):
                continue

    # Legacy translate_z3 entries keyed on full prompt text
    if cache_identity and cache_identity.startswith("translate_z3|"):
        parts = cache_identity.split("|", 2)
        if len(parts) == 3:
            _, condition, action = parts
            for path in _CACHE_DIR.glob("*.json"):
                try:
                    entry = json.loads(path.read_text())
                except (json.JSONDecodeError, OSError):
                    continue
                user = entry.get("user", "")
                if (
                    entry.get("system") == system
                    and f"Condition: {condition}" in user
                    and f"Action: {action}" in user
                    and entry.get("temperature") == temperature
                ):
                    response = entry.get("response")
                    if isinstance(response, str):
                        return response
    return None


def call_llm(
    system: str,
    user: str,
    stage: str = "default",
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    use_cache: bool = True,
    cache_identity: Optional[str] = None,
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

    if use_cache:
        if cache_identity is not None:
            cached = _lookup_cached_response(system, user, temperature, cache_identity)
            if cached is not None:
                return cached
        cached = _lookup_cached_response(system, user, temperature, None)
        if cached is not None:
            return cached

    provider = get_provider()
    lookup_user = cache_identity if cache_identity is not None else user
    key = _cache_key(system, lookup_user, temperature, provider.name())
    path = _cache_path(key)

    try:
        text = provider.complete(system=system, user=user, temperature=temperature, max_tokens=max_tokens)
    except ProviderUnavailable:
        raise

    path.write_text(json.dumps({
        "system": system,
        "user": user,
        "cache_identity": lookup_user,
        "temperature": temperature,
        "provider": provider.name(),
        "stage": stage,
        "response": text,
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