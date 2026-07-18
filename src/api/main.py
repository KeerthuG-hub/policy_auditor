"""
src/api/main.py  —  FastAPI application

Mounts audit and chat routers, CORS for the Vite frontend dev server,
a root endpoint, and /health (used by the frontend sidebar status dot
and healthCheck() in api.ts — previously called but never implemented).
"""
from __future__ import annotations

import logging
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.audit_routes import router as audit_router
from src.api.chat_routes import router as chat_router
from src.llm.base import ProviderUnavailable
from src.llm.client import get_provider

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-30s | %(levelname)-5s | %(message)s",
)

app = FastAPI(
    title="Policy-Verified Chatbot Auditor",
    description=(
        "Formal-verification-backed audit engine for customer service chatbots. "
        "Extracts rules from policy docs, translates to Z3, finds violations, "
        "and powers a live chat with verified/standard/handoff lanes."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(audit_router)
app.include_router(chat_router)


@app.get("/")
def root():
    return {
        "app": "Policy version manager",
        "docs": "/docs",
        "endpoints": {
            "versions": "GET /audit/versions/{company}",
            "upload": "POST /audit/upload_version",
            "compare": "POST /audit/compare",
            "chat_message": "POST /chat/message",
            "chat_history": "GET /chat/history/{id}",
            "health": "GET /health",
        },
    }


@app.get("/health")
def health():
    """Provider health check — is the configured LLM provider reachable?"""
    try:
        provider = get_provider()
        return {"status": "ok", "provider": provider.name(), "healthy": True}
    except ProviderUnavailable as exc:
        return {"status": "degraded", "provider": "none", "healthy": False, "detail": str(exc)}
