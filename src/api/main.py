"""
src/api/main.py  —  FastAPI application

Mounts audit and chat routers, CORS for the Vite frontend dev server,
and a health/root endpoint.
"""
from __future__ import annotations

import logging
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.audit_routes import router as audit_router
from src.api.chat_routes import router as chat_router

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
        "app": "Policy-Verified Chatbot Auditor",
        "docs": "/docs",
        "endpoints": {
            "audit_run": "POST /audit/run",
            "audit_report": "GET /audit/report/{id}",
            "chat_message": "POST /chat/message",
            "chat_history": "GET /chat/history/{id}",
        },
    }
