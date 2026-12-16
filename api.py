import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from main import AUDIT_CSV_PATH, REPORT_TXT_PATH, export_decisions_to_csv, export_decisions_to_txt
from src.copilot import CopilotResponse, UnderwriterCopilot
from src.graph import UnderwritingOrchestrator
from src.schemas import HitlApprovalRequest, TriageRequest, UnderwritingDecision

app = FastAPI(
    title="UK SBTL Risk Appetite & Triage API (v2.2)",
    description=(
        "Enterprise Gen AI Underwriting Triage Service powered by Matryoshka 768d MRL ChromaDB, "
        "Parent-Child Hierarchical Hybrid BM25+Dense RRF + Cross-Encoder Re-Ranking, Pre-Retrieval RBAC, "
        "LangGraph HITL, Read-Only UW Co-Pilot, and Responsible AI Guardrails."
    ),
    version="2.2.0",
)

orchestrator = UnderwritingOrchestrator(force_reindex=False)
copilot = UnderwriterCopilot(orchestrator=orchestrator)
recent_decisions: List[UnderwritingDecision] = []


class CopilotEndpointRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=3, max_length=2000)
    what_if_overrides: Optional[Dict[str, Any]] = None


def resolve_user_clearance(
    x_user_clearance: Optional[str] = Header(default=None, alias="X-User-Clearance"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> int:
    """
    Server-side perimeter identity/clearance resolver (Zero-Trust pattern).
    In production v3.0, claims are decoded from a verified OAuth2/OIDC JWT in Authorization.
    In local v2.2, resolves mapped API tokens or validated X-User-Clearance header (defaults to Tier 2).
    """
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        senior_token = os.getenv("SENIOR_UW_TOKEN", "uw-senior-tier3")
        junior_token = os.getenv("JUNIOR_UW_TOKEN", "uw-broker-tier1")
        if token == senior_token:
            return 3
        if token == junior_token:
            return 1

    if x_user_clearance is not None:
        try:
            tier = int(x_user_clearance)
            if tier in (1, 2, 3):
                return tier
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-User-Clearance header; expected integer 1, 2, or 3.",
            ) from exc

    return 2


@app.get("/health")
def health_check() -> Dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
    return {
        "status": "healthy",
        "service": "uk-sbtl-risk-appetite-v2.2",
        "policy_version": orchestrator.retriever.policy_version,
        "indexed_policy_rules": len(orchestrator.retriever.all_chunks),
        "timestamp_utc": now_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "timestamp_ist": now_ist.strftime("%Y-%m-%d %H:%M:%S IST"),
    }


@app.post("/triage", response_model=UnderwritingDecision)
def triage_application(
    payload: TriageRequest,
    user_clearance: int = Depends(resolve_user_clearance),
) -> Any:
    """Evaluates an unstructured broker submission through the stateful LangGraph underwriting pipeline."""
    try:
        decision, state = orchestrator.run_case(
            broker_notes=payload.broker_notes,
            submission_channel=payload.submission_channel,
            auto_approve_refers=payload.auto_approve_refers,
            user_clearance=user_clearance,
            decompose_queries=getattr(payload, "decompose_queries", False),
            policy_version=getattr(payload, "policy_version", None),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Underwriting pipeline error: {exc}",
        ) from exc

    # If paused at LangGraph HITL checkpoint (auto_approve_refers=False and REFER triggered)
    if decision is None:
        hitl = state.get("hitl_checkpoint")
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={
                "status": "REFER_PENDING_HITL",
                "thread_id": state["thread_id"],
                "message": "Workflow paused at Senior Underwriter HITL checkpoint. Call POST /approve/{thread_id} to resume.",
                "trigger_reasons": hitl.trigger_reasons if hitl else [],
                "ltv_pct": state.get("ltv_pct"),
                "calculated_icr_pct": state.get("calculated_icr_pct"),
            },
        )

    recent_decisions.append(decision)
    export_decisions_to_csv(recent_decisions, AUDIT_CSV_PATH)
    export_decisions_to_txt(recent_decisions, REPORT_TXT_PATH)
    return decision


@app.post("/approve/{thread_id}", response_model=UnderwritingDecision)
def approve_or_reject_hitl(thread_id: str, payload: HitlApprovalRequest) -> UnderwritingDecision:
    """Resumes a paused LangGraph REFER checkpoint after Senior Underwriter review (idempotent)."""
    already_recorded = any(d.thread_id == thread_id for d in recent_decisions)
    try:
        decision = orchestrator.resume_hitl(
            thread_id=thread_id,
            reviewer_id=payload.reviewer_id,
            decision=payload.decision,
            reviewer_notes=payload.reviewer_notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to resume HITL checkpoint: {exc}",
        ) from exc

    if not already_recorded:
        recent_decisions.append(decision)
        export_decisions_to_csv(recent_decisions, AUDIT_CSV_PATH)
        export_decisions_to_txt(recent_decisions, REPORT_TXT_PATH)
    return decision


@app.post("/threads/{thread_id}/copilot", response_model=CopilotResponse)
def ask_underwriter_copilot(
    thread_id: str,
    payload: CopilotEndpointRequest,
    user_clearance: int = Depends(resolve_user_clearance),
) -> CopilotResponse:
    """Read-only, thread-scoped diagnostic Co-Pilot for case interrogation and what-if simulations."""
    try:
        return copilot.ask(
            thread_id=thread_id,
            question=payload.question,
            user_clearance=user_clearance,
            what_if_overrides=payload.what_if_overrides,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Co-Pilot execution error: {exc}",
        ) from exc