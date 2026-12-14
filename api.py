from datetime import datetime, timezone
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse

from main import AUDIT_CSV_PATH, REPORT_TXT_PATH, export_decisions_to_csv, export_decisions_to_txt
from src.graph import UnderwritingOrchestrator
from src.schemas import HitlApprovalRequest, TriageRequest, UnderwritingDecision

app = FastAPI(
    title="UK SBTL Risk Appetite & Triage API (v2.1)",
    description=(
        "Enterprise Gen AI Underwriting Triage Service powered by Matryoshka 768d MRL ChromaDB, "
        "Parent-Child Hierarchical Hybrid BM25+Dense RRF + Cross-Encoder Re-Ranking, Pre-Retrieval RBAC, "
        "LangGraph HITL, and Responsible AI Guardrails."
    ),
    version="2.1.0",
)

orchestrator = UnderwritingOrchestrator(force_reindex=False)
recent_decisions: List[UnderwritingDecision] = []


@app.get("/health")
def health_check() -> Dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
    return {
        "status": "healthy",
        "service": "uk-sbtl-risk-appetite-v2.1",
        "policy_version": orchestrator.retriever.policy_version,
        "indexed_policy_rules": len(orchestrator.retriever.all_chunks),
        "timestamp_utc": now_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "timestamp_ist": now_ist.strftime("%Y-%m-%d %H:%M:%S IST"),
    }


@app.post("/triage", response_model=UnderwritingDecision)
def triage_application(payload: TriageRequest) -> Any:
    """Evaluates an unstructured broker submission through the stateful LangGraph underwriting pipeline."""
    try:
        decision, state = orchestrator.run_case(
            broker_notes=payload.broker_notes,
            submission_channel=payload.submission_channel,
            auto_approve_refers=payload.auto_approve_refers,
            user_clearance=getattr(payload, "user_clearance", 2),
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
    """Resumes a paused LangGraph REFER checkpoint after Senior Underwriter review."""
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

    recent_decisions.append(decision)
    export_decisions_to_csv(recent_decisions, AUDIT_CSV_PATH)
    export_decisions_to_txt(recent_decisions, REPORT_TXT_PATH)
    return decision