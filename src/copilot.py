import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field

from src.appetite_engine import AppetiteEngine
from src.guardrails import SecurityGuardrails
from src.llm_router import LLMRouter, estimate_cost_usd
from src.retriever import HybridExplainableRetriever
from src.schemas import ApplicationFacts, PolicyChunk


class CopilotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=3, max_length=2000)
    user_clearance: int = Field(default=2, ge=1, le=3)


class CopilotResponse(BaseModel):
    thread_id: str
    answer: str
    cited_rules: List[str] = Field(default_factory=list)
    unverified_citations_stripped: List[str] = Field(default_factory=list)
    tools_invoked: List[str] = Field(default_factory=list)
    what_if_simulation: Optional[Dict[str, Any]] = None
    model_used: str = ""
    latency_ms: int = 0
    estimated_cost_usd: float = 0.0


@dataclass
class CopilotSessionMemory:
    session_summary: str = ""
    recent_turns: List[Tuple[str, str]] = field(default_factory=list)  # (user_q, assistant_a)


COPILOT_SYSTEM_PROMPT = """You are a senior UK Specialist Buy-to-Let Underwriting Co-Pilot.
You operate in STRICT READ-ONLY diagnostic mode over an existing underwriting checkpoint.

Rules:
1. Answer ONLY using the provided Case Checkpoint Snapshot, Deterministic What-If Math, and Retrieved Policy Rules.
2. Never invent policy rules, thresholds, or numbers. Cite rules strictly using exact [RULE_XXX] tags present in context.
3. You cannot approve, reject, or modify the underwriting record—remind the underwriter to use the HITL sign-off endpoint for formal decisions.
4. Keep answers concise, structured, and grounded in UK BTL credit risk practice (LTV, Stressed ICR, SPV vs Individual hurdles, EPC, HMO/MUFB).
"""


class UnderwriterCopilot:
    """Read-only, thread-scoped diagnostic Co-Pilot with loop guards and hybrid sliding-window memory."""

    MAX_TOOL_CALLS = 4
    MAX_HISTORY_TURNS = 4

    def __init__(
        self,
        orchestrator: Any,
        router: Optional[LLMRouter] = None,
        guardrails: Optional[SecurityGuardrails] = None,
    ):
        self.orchestrator = orchestrator
        self.router = router or LLMRouter(timeout_ms=30000)
        self.guardrails = guardrails or SecurityGuardrails()
        self.engine: AppetiteEngine = orchestrator.engine
        self.retriever: HybridExplainableRetriever = orchestrator.retriever
        self._sessions: Dict[str, CopilotSessionMemory] = {}

    @staticmethod
    def _hash_call(tool_name: str, args: Dict[str, Any]) -> str:
        payload = f"{tool_name}:{json.dumps(args, sort_keys=True, default=str)}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def _get_checkpoint_snapshot(self, locked_thread_id: str) -> Dict[str, Any]:
        """Tool 1 (Read-Only): Loads checkpoint state strictly for the locked thread_id."""
        config = {"configurable": {"thread_id": locked_thread_id}}
        snapshot = self.orchestrator.graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise KeyError(f"No underwriting checkpoint found for thread_id='{locked_thread_id}'")
        return dict(snapshot.values)

    def _simulate_what_if(
        self,
        base_facts: ApplicationFacts,
        overrides: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Tool 2 (Read-Only): Runs deterministic Python AppetiteEngine on hypothetical parameter overrides."""
        allowed_override_keys = {
            "loan_amount",
            "property_value",
            "monthly_rent",
            "pay_rate_pct",
            "borrower_type",
            "product_type",
            "repayment_type",
            "epc_rating",
            "remaining_lease_years",
        }
        clean_overrides = {k: v for k, v in overrides.items() if k in allowed_override_keys and v is not None}
        sim_facts = base_facts.model_copy(update=clean_overrides)
        (
            verdict,
            ltv_pct,
            stressed_rate_pct,
            calculated_icr_pct,
            required_icr_pct,
            ci_coverage_ratio,
            flags,
            _,
            _,
            hitl_reasons,
        ) = self.engine.evaluate_deterministic(sim_facts)
        return {
            "applied_overrides": clean_overrides,
            "simulated_verdict": verdict,
            "ltv_pct": ltv_pct,
            "stressed_rate_pct": stressed_rate_pct,
            "calculated_icr_pct": calculated_icr_pct,
            "required_icr_pct": required_icr_pct,
            "ci_coverage_ratio": ci_coverage_ratio,
            "risk_flags": [f"{fl.rule_id} ({fl.severity}): {fl.message}" for fl in flags],
            "hitl_reasons": hitl_reasons,
        }

    def _update_hybrid_memory(self, thread_id: str, question: str, answer: str) -> None:
        mem = self._sessions.setdefault(thread_id, CopilotSessionMemory())
        mem.recent_turns.append((question, answer))
        if len(mem.recent_turns) > self.MAX_HISTORY_TURNS:
            oldest_q, oldest_a = mem.recent_turns.pop(0)
            compressed = f"- Q: {oldest_q[:100]} -> A: {oldest_a[:140]}..."
            lines = [ln for ln in mem.session_summary.splitlines() if ln.strip()]
            lines.append(compressed)
            mem.session_summary = "\n".join(lines[-3:])

    def ask(
        self,
        thread_id: str,
        question: str,
        user_clearance: int = 2,
        what_if_overrides: Optional[Dict[str, Any]] = None,
    ) -> CopilotResponse:
        # 1. Pre-flight guardrail scan on user question
        sanitized_q, _, q_audit = self.guardrails.scan_and_redact(question)
        if not q_audit.prompt_injection_clear:
            return CopilotResponse(
                thread_id=thread_id,
                answer=f"Blocked by Pre-Flight Security Guardrail [SEC_GUARD_01]: {q_audit.blocked_reason}",
                tools_invoked=[],
            )

        tools_invoked: List[str] = []
        seen_calls: set[str] = set()

        def record_tool(name: str, args: Dict[str, Any]) -> bool:
            if len(tools_invoked) >= self.MAX_TOOL_CALLS:
                return False
            sig = self._hash_call(name, args)
            if sig in seen_calls:
                return False
            seen_calls.add(sig)
            tools_invoked.append(name)
            return True

        # 2. Locked thread_id read-only checkpoint inspection
        record_tool("inspect_case_checkpoint", {"thread_id": thread_id})
        state_vals = self._get_checkpoint_snapshot(thread_id)
        facts: ApplicationFacts = state_vals.get("facts", ApplicationFacts())
        existing_chunks: List[PolicyChunk] = state_vals.get("retrieved_chunks", [])

        # 3. Optional deterministic what-if simulation
        sim_result: Optional[Dict[str, Any]] = None
        if what_if_overrides and record_tool("simulate_what_if_math", what_if_overrides):
            sim_result = self._simulate_what_if(facts, what_if_overrides)

        # 4. Read-only policy search for follow-up rule questions (bounded by MAX_TOOL_CALLS & cycle guard)
        extra_chunks: List[PolicyChunk] = []
        if record_tool("search_policy_rules", {"query": sanitized_q, "clearance": user_clearance}):
            extra_chunks, _ = self.retriever.retrieve(
                query=sanitized_q,
                triggered_rule_ids=[],
                top_k=4,
                user_clearance=user_clearance,
                policy_version=state_vals.get("policy_version", self.retriever.policy_version),
            )

        merged_rules: Dict[str, PolicyChunk] = {c.rule_id: c for c in existing_chunks}
        for c in extra_chunks:
            merged_rules.setdefault(c.rule_id, c)

        # 5. Build bounded context with hybrid rolling memory
        mem = self._sessions.get(thread_id, CopilotSessionMemory())
        history_block = ""
        if mem.session_summary:
            history_block += f"Earlier Session Summary:\n{mem.session_summary}\n\n"
        if mem.recent_turns:
            turns_txt = "\n".join(f"Underwriter: {q}\nCo-Pilot: {a}" for q, a in mem.recent_turns)
            history_block += f"Recent Dialogue (last {len(mem.recent_turns)} turns):\n{turns_txt}\n\n"

        rules_block = "\n".join(
            f"[{r.rule_id}] ({r.heading}): {r.content[:450]}" for r in merged_rules.values()
        ) or "No policy rules retrieved."

        checkpoint_summary = {
            "thread_id": thread_id,
            "final_decision": state_vals.get("final_decision"),
            "ltv_pct": state_vals.get("ltv_pct"),
            "stressed_rate_pct": state_vals.get("stressed_rate_pct"),
            "calculated_icr_pct": state_vals.get("calculated_icr_pct"),
            "required_icr_pct": state_vals.get("required_icr_pct"),
            "ci_coverage_ratio": state_vals.get("ci_coverage_ratio"),
            "facts": facts.model_dump(exclude_none=True),
            "risk_flags": [fl.model_dump() for fl in state_vals.get("risk_flags", [])],
            "hitl_checkpoint": (
                state_vals["hitl_checkpoint"].model_dump() if state_vals.get("hitl_checkpoint") else None
            ),
        }

        user_prompt = (
            f"{history_block}"
            f"<case_checkpoint_snapshot>\n{json.dumps(checkpoint_summary, indent=2, default=str)}\n</case_checkpoint_snapshot>\n\n"
            f"<what_if_simulation>\n{json.dumps(sim_result, indent=2, default=str) if sim_result else 'None'}\n</what_if_simulation>\n\n"
            f"<retrieved_policies>\n{rules_block}\n</retrieved_policies>\n\n"
            f"Underwriter Question: {sanitized_q}"
        )

        raw_answer, latency_ms, p_tok, c_tok, model_used = self.router.generate(
            contents=user_prompt,
            system_instruction=COPILOT_SYSTEM_PROMPT,
            temperature=0.1,
            max_output_tokens=700,
        )

        allowed_ids = set(merged_rules.keys()) | {fl.rule_id for fl in state_vals.get("risk_flags", [])}
        verified_answer, post_audit = self.guardrails.verify_citations(raw_answer, allowed_ids)
        self._update_hybrid_memory(thread_id, sanitized_q, verified_answer)

        return CopilotResponse(
            thread_id=thread_id,
            answer=verified_answer,
            cited_rules=sorted(allowed_ids),
            unverified_citations_stripped=post_audit.unverified_citations_stripped,
            tools_invoked=tools_invoked,
            what_if_simulation=sim_result,
            model_used=model_used,
            latency_ms=latency_ms,
            estimated_cost_usd=estimate_cost_usd(model_used, p_tok, c_tok),
        )