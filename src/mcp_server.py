import json
from typing import Optional

from src.appetite_engine import AppetiteEngine
from src.retriever import HybridExplainableRetriever
from src.schemas import ApplicationFacts

try:
    from mcp.server.fastmcp import FastMCP  # type: ignore
except ImportError:  # pragma: no cover
    from fastmcp import FastMCP  # type: ignore

mcp = FastMCP("uk-sbtl-risk-appetite-readonly")

_retriever: Optional[HybridExplainableRetriever] = None
_engine: Optional[AppetiteEngine] = None


def _get_retriever() -> HybridExplainableRetriever:
    global _retriever
    if _retriever is None:
        _retriever = HybridExplainableRetriever(force_reindex=False)
    return _retriever


def _get_engine() -> AppetiteEngine:
    global _engine
    if _engine is None:
        _engine = AppetiteEngine()
    return _engine


@mcp.tool()
def search_sbtl_policy(
    query: str,
    user_clearance: int = 2,
    domain_filter: Optional[str] = None,
    decompose_queries: bool = False,
    top_k: int = 5,
) -> str:
    """
    Read-only Hybrid RAG policy lookup over UK SBTL lending rules.
    Enforces numeric RBAC clearance (1=broker_support, 2=underwriter, 3=senior_underwriter).
    """
    chunks, tokens_used = _get_retriever().retrieve(
        query=query,
        top_k=top_k,
        domain_filter=domain_filter,
        user_clearance=user_clearance,
        decompose_queries=decompose_queries,
    )
    results = [
        {
            "rule_id": c.rule_id,
            "policy_domain": c.policy_domain,
            "heading": c.heading,
            "min_clearance": c.min_clearance,
            "rerank_score": c.rerank_score,
            "content": c.content,
        }
        for c in chunks
    ]
    return json.dumps({"tokens_used": tokens_used, "matched_rules": results}, indent=2)


@mcp.tool()
def simulate_sbtl_underwriting(
    loan_amount: float,
    property_value: float,
    monthly_rent: float,
    pay_rate_pct: float,
    borrower_type: str = "Limited_Company_SPV",
    property_type: str = "Standard_House",
    product_type: str = "5_Year_Fixed",
    repayment_type: str = "Interest_Only",
    loan_term_years: int = 25,
    epc_rating: Optional[str] = "C",
    existing_btl_count: int = 0,
    months_owned: Optional[int] = None,
    early_remortgage_reason: Optional[str] = None,
    loan_purpose: str = "Purchase",
    remaining_lease_years: Optional[int] = None,
    ccj_count_36m: int = 0,
    solicitor_on_lender_exchange: bool = True,
) -> str:
    """
    Read-only deterministic UK SBTL credit math & appetite simulator.
    Never mutates LangGraph state or approves live applications.
    """
    facts = ApplicationFacts(
        borrower_type=borrower_type,  # type: ignore[arg-type]
        property_type=property_type,  # type: ignore[arg-type]
        loan_amount=loan_amount,
        property_value=property_value,
        monthly_rent=monthly_rent,
        pay_rate_pct=pay_rate_pct,
        product_type=product_type,  # type: ignore[arg-type]
        repayment_type=repayment_type,  # type: ignore[arg-type]
        loan_term_years=loan_term_years,
        epc_rating=epc_rating,  # type: ignore[arg-type]
        existing_btl_count=existing_btl_count,
        months_owned=months_owned,
        early_remortgage_reason=early_remortgage_reason,  # type: ignore[arg-type]
        loan_purpose=loan_purpose,  # type: ignore[arg-type]
        remaining_lease_years=remaining_lease_years,
        ccj_count_36m=ccj_count_36m,
        solicitor_on_lender_exchange=solicitor_on_lender_exchange,
    )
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
    ) = _get_engine().evaluate_deterministic(facts)

    payload = {
        "simulated_decision": verdict,
        "ltv_pct": ltv_pct,
        "stressed_rate_pct": stressed_rate_pct,
        "calculated_icr_pct": calculated_icr_pct,
        "required_icr_pct": required_icr_pct,
        "ci_coverage_ratio": ci_coverage_ratio,
        "hitl_reasons": hitl_reasons,
        "risk_flags": [f.model_dump() for f in flags],
        "pending_documents": docs.pending_to_request,
        "recommended_actions": actions,
    }
    return json.dumps(payload, indent=2)


if __name__ == "__main__":
    mcp.run()