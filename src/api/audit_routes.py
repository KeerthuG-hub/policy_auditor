"""
src/api/audit_routes.py

POST /audit/run     — runs Stages 1–6, returns findings + report id
GET  /audit/report/{id} — rendered markdown/HTML report
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Dict

from fastapi import APIRouter, HTTPException

from src.api.models import (
    AuditReportResponse,
    AuditRunRequest,
    AuditSummaryResponse,
    FindingResponse,
)
from src.audit.classify import classify, summary_counts
from src.audit.extract_rules import extract_rules
from src.audit.ingest import ingest
from src.audit.report import render_html, render_markdown
from src.audit.solve import solve
from src.audit.translate_z3 import translate_rules
from src.core.rule_matching import match_rules
from src.core.schema import Finding
from src.core.variables import VariableRegistry

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/audit", tags=["audit"])

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# In-memory result store (swap for DB in production)
_store: Dict[str, dict] = {}


def _finding_to_response(f: Finding) -> FindingResponse:
    return FindingResponse(
        status=f.status.value,
        policy_rule_id=f.policy_rule.id if f.policy_rule else None,
        policy_rule_text=f.policy_rule.raw_text if f.policy_rule else None,
        bot_rule_id=f.bot_rule.id if f.bot_rule else None,
        bot_rule_text=f.bot_rule.raw_text if f.bot_rule else None,
        counterexample=f.counterexample,
        detail=f.detail,
    )


@router.post("/run", response_model=AuditSummaryResponse)
def run_audit(req: AuditRunRequest) -> AuditSummaryResponse:
    """Execute the full audit pipeline (Stages 1–6)."""
    try:
        chunks = ingest(req.company)
        
        registry_path = _REPO_ROOT / "data" / req.company / "variables.json"
        registry = VariableRegistry(registry_path)
        
        rules = extract_rules(chunks, registry=registry)
        translated = translate_rules(rules, req.company, registry)

        pairs = match_rules(rules)
        findings = solve(pairs, translated)
        findings = classify(findings)

        audit_id = uuid.uuid4().hex[:12]
        _store[audit_id] = {"company": req.company, "findings": findings}

        return AuditSummaryResponse(
            id=audit_id,
            company=req.company,
            findings_count=len(findings),
            counts=summary_counts(findings),
            findings=[_finding_to_response(f) for f in findings],
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.exception("Audit pipeline failed")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/report/{audit_id}", response_model=AuditReportResponse)
def get_report(audit_id: str) -> AuditReportResponse:
    """Retrieve rendered audit report."""
    entry = _store.get(audit_id)
    if not entry:
        raise HTTPException(status_code=404, detail=f"Audit '{audit_id}' not found")

    findings = entry["findings"]
    company = entry["company"]

    return AuditReportResponse(
        id=audit_id,
        company=company,
        markdown=render_markdown(findings, company),
        html=render_html(findings, company),
    )
