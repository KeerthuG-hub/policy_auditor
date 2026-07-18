"""Policy-version upload, timeline, and outcome comparison endpoints."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse

from src.api.models import CompareResponse, FindingResponse, VersionListResponse, VersionResponse
from src.audit.classify import classify, summary_counts
from src.audit.diff_versions import compare_versions
from src.audit.extract_rules import extract_rules
from src.audit.ingest import ingest_version, load_versions, validate_company_name
from src.audit.translate_z3 import translate_rules
from src.core.rule_matching import match_versions
from src.core.schema import Finding, FindingStatus
from src.core.variables import VariableRegistry
from src.live.audit_cache import invalidate as invalidate_live_cache
from src.llm.client import call_llm

router = APIRouter(prefix="/audit", tags=["audit"])
_ROOT = Path(__file__).resolve().parent.parent.parent


def _versions_path(company: str) -> Path:
    validate_company_name(company)
    return _ROOT / "data" / company / "versions.json"


def _finding_response(finding: Finding) -> FindingResponse:
    return FindingResponse(
        status=finding.status.value,
        old_rule_id=finding.old_rule.id if finding.old_rule else None,
        old_rule_text=finding.old_rule.raw_text if finding.old_rule else None,
        new_rule_id=finding.new_rule.id if finding.new_rule else None,
        new_rule_text=finding.new_rule.raw_text if finding.new_rule else None,
        counterexample=finding.counterexample,
        detail=finding.detail,
        summary=finding.summary,
    )


def _summarise(finding: Finding) -> str:
    if finding.status != FindingStatus.DRIFTED:
        return ""
    try:
        return call_llm(
            system="Write concise customer-facing policy change summaries.",
            user=("Summarize this policy outcome change in one sentence. Do not mention tools or analysis.\n"
                  f"Earlier: {finding.old_rule.raw_text if finding.old_rule else ''}\n"
                  f"Current: {finding.new_rule.raw_text if finding.new_rule else ''}"),
            stage="standard_response",
        ).strip()
    except Exception:
        return "A policy outcome changed and should be reviewed."


def _rules_for(company: str, version_id: str):
    registry = VariableRegistry(_ROOT / "data" / company / "variables.json")
    rules = extract_rules(ingest_version(company, version_id), registry=registry)
    return rules, translate_rules(rules, company, registry)


@router.get("/versions/{company}", response_model=VersionListResponse)
def get_versions(company: str) -> VersionListResponse:
    try:
        data = load_versions(company)
        return VersionListResponse(company=company, current=data["current"], versions=[VersionResponse(**item) for item in data["versions"]])
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/upload_version", response_model=VersionResponse)
async def upload_version(company: str = Form(...), file: UploadFile = File(...), label: str = Form("")) -> VersionResponse:
    try:
        path = _versions_path(company)
        if not file.filename or not file.filename.lower().endswith(".md"):
            raise HTTPException(status_code=400, detail="Please upload a Markdown policy file.")
        content = await file.read()
        if not content.strip():
            raise HTTPException(status_code=400, detail="The policy file is empty.")
        data = json.loads(path.read_text())
        version_id = f"v{len(data['versions']) + 1}"
        policies = path.parent / "policies"
        policies.mkdir(exist_ok=True)
        (policies / f"{version_id}.md").write_bytes(content)
        entry = {"id": version_id, "uploaded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "filename": file.filename, "label": label.strip()}
        data["versions"].append(entry)
        data["current"] = version_id
        path.write_text(json.dumps(data, indent=2) + "\n")
        invalidate_live_cache(company)
        return VersionResponse(**entry)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/compare", response_model=CompareResponse)
def compare(company: str, old_id: str, new_id: str) -> CompareResponse:
    try:
        old_rules, old_translated = _rules_for(company, old_id)
        new_rules, new_translated = _rules_for(company, new_id)
        findings = classify(compare_versions(match_versions(old_rules, new_rules), old_translated + new_translated))
        for finding in findings:
            finding.summary = _summarise(finding)
        summaries = [finding.summary for finding in findings if finding.summary]
        if summaries:
            timeline_path = _versions_path(company)
            timeline = json.loads(timeline_path.read_text())
            for version in timeline["versions"]:
                if version["id"] == new_id:
                    version["summary"] = summaries[0]
                    break
            timeline_path.write_text(json.dumps(timeline, indent=2) + "\n")
        return CompareResponse(company=company, old_version=old_id, new_version=new_id, counts=summary_counts(findings), findings=[_finding_response(item) for item in findings])
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/policy/{company}/{version_id}", response_class=PlainTextResponse)
def get_policy_content(company: str, version_id: str) -> str:
    try:
        validate_company_name(company)
        import re
        if not re.fullmatch(r"v[1-9][0-9]*", version_id):
            raise HTTPException(status_code=400, detail="Invalid version ID format.")
        
        path = _ROOT / "data" / company / "policies" / f"{version_id}.md"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Policy version not found.")
        return path.read_text(encoding="utf-8")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

