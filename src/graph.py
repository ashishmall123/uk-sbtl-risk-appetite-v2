import time
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional, Tuple, TypedDict
from zoneinfo import ZoneInfo

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph

from src.appetite_engine import AppetiteEngine
from src.extractor import FactExtractor
from src.guardrails import SecurityGuardrails
from src.llm_router import estimate_cost_usd
from src.retriever import HybridExplainableRetriever
from src.schemas import (
    ApplicationFacts,
    DocumentChecklist,
    GuardrailAudit,
    HitlCheckpoint,
    NodeTelemetry,
    PolicyChunk,
    RiskFlag,
    UnderwritingDecision,
)


class UnderwritingState(TypedDict, total=False):
    thread_id: str
    submission_channel: str
    policy_version: str
    auto_approve_refers: bool
    user_clearance: int
    decompose_queries: bool
    raw_broker_notes: str
    sanitized_notes: str
    wrapped_notes: str
    pii_vault: Dict[str, str]

    guardrail_audit: GuardrailAudit
    facts: ApplicationFacts
    final_decision: str
    ltv_pct: Optional[float]
    stressed_rate_pct: Optional[float]
    calculated_icr_pct: Optional[float]
    required_icr_pct: Optional[float]
    ci_coverage_ratio: Optional[float]

    risk_flags: List[RiskFlag]
    documents: DocumentChecklist
    recommendations_and_actions: List[str]
    hitl_checkpoint: HitlCheckpoint

    retrieved_chunks: List[PolicyChunk]
    commentary: str
    node_telemetry: List[NodeTelemetry]
    decision_output: UnderwritingDecision


class UnderwritingOrchestrator:
    """LangGraph stateful underwriting workflow with HITL checkpointing."""

    def __init__(self, force_reindex: bool = False):
        self.guardrails = SecurityGuardrails()
        self.extractor = FactExtractor()
        self.engine = AppetiteEngine()
        self.retriever = HybridExplainableRetriever(force_reindex=force_reindex)
        serde = JsonPlusSerializer(
            allowed_msgpack_modules=[
                ("src.schemas", "ApplicationFacts"),
                ("src.schemas", "DocumentChecklist"),
                ("src.schemas", "GuardrailAudit"),
                ("src.schemas", "HitlCheckpoint"),
                ("src.schemas", "NodeTelemetry"),
                ("src.schemas", "PolicyChunk"),
                ("src.schemas", "RiskFlag"),
                ("src.schemas", "UnderwritingDecision"),
            ]
        )
        self.checkpointer = MemorySaver(serde=serde)
        self.graph = self._build_graph()

    def _node_guardrails(self, state: UnderwritingState) -> Dict:
        t0 = time.perf_counter()
        sanitized, vault, audit = self.guardrails.scan_and_redact(state["raw_broker_notes"])
        wrapped = self.guardrails.wrap_untrusted_input(sanitized)
        ms = max(1, int((time.perf_counter() - t0) * 1000))
        telemetry = list(state.get("node_telemetry", []))
        telemetry.append(NodeTelemetry(node_name="Node 1 (Guardrails)", latency_ms=ms))

        update: Dict = {
            "sanitized_notes": sanitized,
            "wrapped_notes": wrapped,
            "pii_vault": vault,
            "guardrail_audit": audit,
            "node_telemetry": telemetry,
        }
        if not audit.prompt_injection_clear:
            update["final_decision"] = "REJECTED"
            update["risk_flags"] = [
                RiskFlag(
                    severity="KNOCKOUT",
                    rule_id="SEC_GUARD_01",
                    message=audit.blocked_reason or "Prompt injection blocked by pre-flight security guardrail.",
                )
            ]
            update["recommendations_and_actions"] = [
                "Security alert logged; broker submission rejected prior to LLM execution."
            ]
            update["commentary"] = (
                "### 1. Executive Decision & Deal Overview\n"
                "Submission **REJECTED** immediately by Pre-Flight Security Guardrails [SEC_GUARD_01]. "
                "Adversarial prompt-injection instructions were detected in the broker note."
            )
        return update

    def _node_extract(self, state: UnderwritingState) -> Dict:
        facts, telem = self.extractor.extract(state["wrapped_notes"])
        if telem.estimated_cost_usd == 0.0 and (telem.prompt_tokens > 0 or telem.completion_tokens > 0):
            telem.estimated_cost_usd = estimate_cost_usd(
                telem.model_used or "", telem.prompt_tokens, telem.completion_tokens
            )
        telemetry = list(state.get("node_telemetry", []))
        telemetry.append(telem)
        return {"facts": facts, "node_telemetry": telemetry}

    def _node_rule_engine(self, state: UnderwritingState) -> Dict:
        t0 = time.perf_counter()
        (
            verdict,
            ltv_pct,
            stressed_rate_pct,
            calculated_icr_pct,
            required_icr_pct,
            ci_coverage_ratio,
            flags,
            docs,
            actions,
            hitl_reasons,
        ) = self.engine.evaluate_deterministic(state["facts"])
        ms = max(1, int((time.perf_counter() - t0) * 1000))

        telemetry = list(state.get("node_telemetry", []))
        telemetry.append(NodeTelemetry(node_name="Node 3 (Rule Engine)", latency_ms=ms, model_used="Deterministic Python"))

        hitl = HitlCheckpoint(
            triggered=bool(hitl_reasons),
            status="PENDING_REVIEW" if hitl_reasons else "NOT_REQUIRED",
            trigger_reasons=hitl_reasons,
        )

        if hitl_reasons and state.get("auto_approve_refers", False):
            now_utc = datetime.now(timezone.utc)
            now_ist = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
            hitl.status = "APPROVED_BY_HUMAN"
            hitl.reviewer_id = "auto_policy_delegate@underwriting.uk"
            hitl.reviewer_notes = "Auto-approved in batch mode (--auto-approve-refers enabled)."
            hitl.reviewed_at_utc = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
            hitl.reviewed_at_ist = now_ist.strftime("%Y-%m-%d %H:%M:%S IST")
            verdict = "APPROVED_WITH_CONDITIONS"

        return {
            "final_decision": verdict,
            "ltv_pct": ltv_pct,
            "stressed_rate_pct": stressed_rate_pct,
            "calculated_icr_pct": calculated_icr_pct,
            "required_icr_pct": required_icr_pct,
            "ci_coverage_ratio": ci_coverage_ratio,
            "risk_flags": flags,
            "documents": docs,
            "recommendations_and_actions": actions,
            "hitl_checkpoint": hitl,
            "node_telemetry": telemetry,
        }

    def _node_hitl_gate(self, state: UnderwritingState) -> Dict:
        """Checkpoint node: LangGraph interrupts BEFORE this node when HITL review is pending."""
        hitl = state.get("hitl_checkpoint", HitlCheckpoint())
        verdict = state.get("final_decision", "REFER_PENDING_HITL")
        actions = list(state.get("recommendations_and_actions", []))

        if hitl.status == "APPROVED_BY_HUMAN":
            verdict = "APPROVED_WITH_CONDITIONS"
            actions = [
                f"HITL Exception Approved by {hitl.reviewer_id}: {hitl.reviewer_notes}",
                "Proceed to formal packaging subject to mandatory pre-offer document checklist.",
            ]
        elif hitl.status == "REJECTED_BY_HUMAN":
            verdict = "REJECTED"
            actions = [
                f"HITL Exception Declined by {hitl.reviewer_id}: {hitl.reviewer_notes}",
                "Issue formal decline notice to broker.",
            ]

        return {"final_decision": verdict, "recommendations_and_actions": actions}

    def _node_hybrid_rag(self, state: UnderwritingState) -> Dict:
        t0 = time.perf_counter()
        facts = state["facts"]
        flags = state.get("risk_flags", [])

        query_parts = [
            f"UK SBTL {facts.borrower_type or ''} {facts.property_type or ''} {facts.loan_purpose or ''}",
            f"LTV {state.get('ltv_pct', '')}% ICR {state.get('calculated_icr_pct', '')}%",
            " ".join(f"{fl.rule_id} {fl.message}" for fl in flags),
        ]
        search_query = " | ".join(query_parts)
        triggered_ids = [fl.rule_id for fl in flags]
        chunks, embed_tokens = self.retriever.retrieve(
            query=search_query,
            triggered_rule_ids=triggered_ids,
            top_k=8,
            user_clearance=state.get("user_clearance", 2),
            decompose_queries=state.get("decompose_queries", False),
            policy_version=state.get("policy_version", self.retriever.policy_version),
        )
        ms = max(1, int((time.perf_counter() - t0) * 1000))
        embed_cost = estimate_cost_usd("gemini/gemini-embedding-001", embed_tokens, 0)

        telemetry = list(state.get("node_telemetry", []))
        telemetry.append(
            NodeTelemetry(
                node_name="Node 4 (Hybrid RAG)",
                latency_ms=ms,
                prompt_tokens=embed_tokens,
                model_used="ChromaDB+BM25+MiniLM",
                estimated_cost_usd=embed_cost,
            )
        )
        return {"retrieved_chunks": chunks, "node_telemetry": telemetry}

    def _node_commentary_and_finalize(self, state: UnderwritingState) -> Dict:
        telemetry = list(state.get("node_telemetry", []))
        audit = state["guardrail_audit"]
        vault = state.get("pii_vault", {})
        chunks = state.get("retrieved_chunks", [])

        if state["final_decision"] == "INSUFFICIENT_DATA":
            commentary = (
                "### 1. Executive Decision & Deal Overview\n"
                "Application placed on hold (**INSUFFICIENT_DATA**). Mandatory core underwriting figures "
                "were omitted from the broker submission [RULE_GEN_01].\n\n"
                "### 2. Affordability & Stress-Test Analysis\n"
                "Stressed ICR and LTV calculations could not be completed due to missing loan, valuation, "
                "rent, or pay-rate inputs.\n\n"
                "### 3. Policy Exceptions, Risk Flags & Mitigants\n"
                "Automated abstention triggered to prevent speculative underwriting assumptions.\n\n"
                "### 4. Mandatory Packaging & Pre-Offer Conditions\n"
                "Please supply the missing figures listed in Section 5 to resume automated triage."
            )
        elif not audit.prompt_injection_clear:
            commentary = state.get("commentary", "Blocked by security guardrail.")
        else:
            raw_commentary, comm_telem = self.engine.generate_commentary(
                facts=state["facts"],
                final_decision=state["final_decision"],
                ltv_pct=state.get("ltv_pct"),
                stressed_rate_pct=state.get("stressed_rate_pct"),
                calculated_icr_pct=state.get("calculated_icr_pct"),
                required_icr_pct=state.get("required_icr_pct"),
                ci_coverage_ratio=state.get("ci_coverage_ratio"),
                flags=state.get("risk_flags", []),
                retrieved_chunks=chunks,
            )
            if comm_telem.estimated_cost_usd == 0.0 and (
                comm_telem.prompt_tokens > 0 or comm_telem.completion_tokens > 0
            ):
                comm_telem.estimated_cost_usd = estimate_cost_usd(
                    comm_telem.model_used or "", comm_telem.prompt_tokens, comm_telem.completion_tokens
                )
            telemetry.append(comm_telem)
            allowed_ids = {c.rule_id for c in chunks} | {f.rule_id for f in state.get("risk_flags", [])}
            verified_commentary, audit = self.guardrails.verify_citations(raw_commentary, allowed_ids, audit)
            commentary = self.guardrails.rehydrate_text(verified_commentary, vault)

        facts = state.get("facts", ApplicationFacts())
        applicant_name = self.guardrails.rehydrate_text(facts.applicant_name or "UNSPECIFIED", vault)
        case_ref = facts.case_reference or f"CASE-{state['thread_id'][-6:].upper()}"

        now_utc = datetime.now(timezone.utc)
        now_ist = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))

        total_latency = sum(t.latency_ms for t in telemetry)
        total_tokens = sum(t.prompt_tokens + t.completion_tokens for t in telemetry)
        total_cost = round(sum(t.estimated_cost_usd for t in telemetry), 6)
        any_fallback = any(t.fallback_triggered for t in telemetry)
        cited_rules = sorted({c.rule_id for c in chunks} | {f.rule_id for f in state.get("risk_flags", [])})

        decision_obj = UnderwritingDecision(
            thread_id=state["thread_id"],
            timestamp_utc=now_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
            timestamp_ist=now_ist.strftime("%Y-%m-%d %H:%M:%S IST"),
            submission_channel=state.get("submission_channel", "cli_batch"),
            policy_version=state.get("policy_version", self.retriever.policy_version),
            case_reference=case_ref,
            applicant_name=applicant_name,
            final_decision=state["final_decision"],
            ltv_pct=state.get("ltv_pct"),
            stressed_rate_pct=state.get("stressed_rate_pct"),
            calculated_icr_pct=state.get("calculated_icr_pct"),
            required_icr_pct=state.get("required_icr_pct"),
            ci_coverage_ratio=state.get("ci_coverage_ratio"),
            guardrail_audit=audit,
            hitl_checkpoint=state.get("hitl_checkpoint", HitlCheckpoint()),
            risk_flags=state.get("risk_flags", []),
            documents=state.get("documents", DocumentChecklist()),
            recommendations_and_actions=state.get("recommendations_and_actions", []),
            retrieved_rules=[
                {"rule_id": c.rule_id, "rerank_score": c.rerank_score or 0.0} for c in chunks
            ],
            cited_rules=cited_rules,
            underwriter_commentary=commentary,
            node_telemetry=telemetry,
            total_latency_ms=total_latency,
            total_tokens=total_tokens,
            total_estimated_cost_usd=total_cost,
            any_fallback_triggered=any_fallback,
        )

        return {
            "guardrail_audit": audit,
            "commentary": commentary,
            "node_telemetry": telemetry,
            "decision_output": decision_obj,
        }

    @staticmethod
    def _route_after_guardrails(state: UnderwritingState) -> Literal["extract", "finalize"]:
        if not state["guardrail_audit"].prompt_injection_clear:
            return "finalize"
        return "extract"

    @staticmethod
    def _route_after_rules(state: UnderwritingState) -> Literal["hitl_gate", "hybrid_rag", "finalize"]:
        verdict = state["final_decision"]
        if verdict == "INSUFFICIENT_DATA":
            return "finalize"
        if verdict == "REFER_PENDING_HITL":
            return "hitl_gate"
        return "hybrid_rag"

    def _build_graph(self):
        builder = StateGraph(UnderwritingState)
        builder.add_node("guardrails", self._node_guardrails)
        builder.add_node("extract", self._node_extract)
        builder.add_node("rule_engine", self._node_rule_engine)
        builder.add_node("hitl_gate", self._node_hitl_gate)
        builder.add_node("hybrid_rag", self._node_hybrid_rag)
        builder.add_node("finalize", self._node_commentary_and_finalize)

        builder.add_edge(START, "guardrails")
        builder.add_conditional_edges("guardrails", self._route_after_guardrails)
        builder.add_edge("extract", "rule_engine")
        builder.add_conditional_edges("rule_engine", self._route_after_rules)
        builder.add_edge("hitl_gate", "hybrid_rag")
        builder.add_edge("hybrid_rag", "finalize")
        builder.add_edge("finalize", END)

        return builder.compile(
            checkpointer=self.checkpointer,
            interrupt_before=["hitl_gate"],
        )

    def run_case(
        self,
        broker_notes: str,
        submission_channel: str = "cli_batch",
        auto_approve_refers: bool = True,
        thread_id: Optional[str] = None,
        user_clearance: int = 2,
        decompose_queries: bool = False,
        policy_version: Optional[str] = None,
    ) -> Tuple[Optional[UnderwritingDecision], UnderwritingState]:
        tid = thread_id or f"thr_{uuid.uuid4().hex[:8]}"
        config = {"configurable": {"thread_id": tid}}

        initial_state: UnderwritingState = {
            "thread_id": tid,
            "submission_channel": submission_channel,
            "policy_version": policy_version or self.retriever.policy_version,
            "auto_approve_refers": auto_approve_refers,
            "user_clearance": user_clearance,
            "decompose_queries": decompose_queries,
            "raw_broker_notes": broker_notes,
            "node_telemetry": [],
        }
        result_state = self.graph.invoke(initial_state, config=config)
        return result_state.get("decision_output"), result_state

    def resume_hitl(
        self,
        thread_id: str,
        reviewer_id: str,
        decision: Literal["APPROVE", "REJECT"],
        reviewer_notes: str,
    ) -> UnderwritingDecision:
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = self.graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise KeyError(f"No paused underwriting thread found for thread_id='{thread_id}'")

        # Idempotency guard: if this thread was already resolved, return the existing decision
        existing_hitl: Optional[HitlCheckpoint] = snapshot.values.get("hitl_checkpoint")
        existing_decision: Optional[UnderwritingDecision] = snapshot.values.get("decision_output")
        if (
            existing_hitl
            and existing_hitl.status in ("APPROVED_BY_HUMAN", "REJECTED_BY_HUMAN")
            and existing_decision is not None
        ):
            return existing_decision

        now_utc = datetime.now(timezone.utc)
        now_ist = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))

        hitl: HitlCheckpoint = existing_hitl or HitlCheckpoint(triggered=True)
        hitl.status = "APPROVED_BY_HUMAN" if decision == "APPROVE" else "REJECTED_BY_HUMAN"
        hitl.reviewer_id = reviewer_id
        hitl.reviewer_notes = reviewer_notes
        hitl.reviewed_at_utc = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
        hitl.reviewed_at_ist = now_ist.strftime("%Y-%m-%d %H:%M:%S IST")

        self.graph.update_state(config, {"hitl_checkpoint": hitl})
        final_state = self.graph.invoke(None, config=config)
        return final_state["decision_output"]