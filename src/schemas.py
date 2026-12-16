from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class PolicyChunk(BaseModel):
    rule_id: str
    policy_domain: str
    source_file: str
    heading: str
    content: str
    content_hash: str
    policy_version: str = "2026.12"
    min_clearance: int = 1  # 1=broker_support, 2=underwriter, 3=senior_underwriter
    effective_date: str = "2026-12-01"
    authority_rank: int = 1
    allowed_groups: List[str] = Field(default_factory=lambda: ["underwriting_all"])
    rerank_score: Optional[float] = None


class ApplicationFacts(BaseModel):
    """Schema-constrained entity extraction contract (bias-isolated: no DOB, gender, or nationality)."""
    model_config = ConfigDict(extra="ignore")

    case_reference: Optional[str] = Field(default=None, description="Broker or lender case reference ID if stated")
    applicant_name: Optional[str] = Field(default=None, description="Primary individual or corporate SPV borrower name")
    borrower_type: Optional[Literal["Individual", "Limited_Company_SPV", "LLP", "Trading_Company"]] = None
    spv_sic_codes_valid: Optional[bool] = Field(default=None, description="True if SPV uses valid BTL SIC codes (68100, 68209, 68320)")
    uk_resident: Optional[bool] = None
    landlord_experience_years: Optional[float] = None
    first_time_landlord: Optional[bool] = None

    # Portfolio
    existing_btl_count: Optional[int] = Field(default=None, description="Number of existing mortgaged BTL properties excluding subject")
    portfolio_total_value: Optional[float] = None
    portfolio_total_debt: Optional[float] = None
    portfolio_monthly_rent: Optional[float] = None

    # Subject Property
    property_address: Optional[str] = None
    property_type: Optional[Literal["Standard_House", "Standard_Flat", "HMO_Small", "HMO_Large", "MUFB", "Holiday_Let", "Commercial"]] = None
    hmo_bedrooms: Optional[int] = None
    mufb_units: Optional[int] = None
    tenure: Optional[Literal["Freehold", "Leasehold"]] = None
    remaining_lease_years: Optional[int] = None
    epc_rating: Optional[Literal["A", "B", "C", "D", "E", "F", "G"]] = None
    above_commercial: Optional[bool] = None
    new_build: Optional[bool] = None

    # Valuation, Loan & Affordability
    property_value: Optional[float] = Field(default=None, description="Estimated market value in GBP")
    purchase_price: Optional[float] = Field(default=None, description="Purchase price in GBP if purchase")
    loan_amount: Optional[float] = Field(default=None, description="Net loan requested in GBP")
    loan_purpose: Optional[Literal["Purchase", "Remortgage", "Capital_Raising_Remortgage"]] = None
    repayment_type: Optional[Literal["Interest_Only", "Capital_And_Interest"]] = None
    loan_term_years: Optional[int] = None
    product_type: Optional[Literal["2_Year_Fixed", "5_Year_Fixed", "Tracker"]] = None
    pay_rate_pct: Optional[float] = Field(default=None, description="Initial pay rate percentage e.g. 4.50")
    monthly_rent: Optional[float] = Field(default=None, description="Gross monthly passing or market rent in GBP")

    # Ownership & Exceptions
    months_owned: Optional[int] = Field(default=None, description="Months owned for remortgage; 0 if purchase")
    early_remortgage_reason: Optional[Literal["Inherited_Probate", "Refurbishment_Uplift", "Cash_Purchase_Refinance", "None"]] = None
    grant_of_probate_held: Optional[bool] = None

    # Credit & Legal
    ccj_count_36m: Optional[int] = None
    default_count_36m: Optional[int] = None
    mortgage_arrears_36m: Optional[int] = None
    bankruptcy_or_iva: Optional[bool] = None
    solicitor_name: Optional[str] = None
    solicitor_on_lender_exchange: Optional[bool] = None
    solicitor_cqs_accredited: Optional[bool] = None


class RiskFlag(BaseModel):
    severity: Literal["KNOCKOUT", "REFER", "CONDITION", "INFO"]
    rule_id: str
    message: str


class DocumentChecklist(BaseModel):
    completed: List[str] = Field(default_factory=list)
    pending_to_request: List[str] = Field(default_factory=list)


class GuardrailAudit(BaseModel):
    prompt_injection_clear: bool = True
    blocked_reason: Optional[str] = None
    pii_entities_masked: int = 0
    masked_entity_types: List[str] = Field(default_factory=list)
    bias_isolation_passed: bool = True
    citation_faithfulness_verified: bool = True
    unverified_citations_stripped: List[str] = Field(default_factory=list)


class HitlCheckpoint(BaseModel):
    triggered: bool = False
    status: Literal["NOT_REQUIRED", "PENDING_REVIEW", "APPROVED_BY_HUMAN", "REJECTED_BY_HUMAN"] = "NOT_REQUIRED"
    trigger_reasons: List[str] = Field(default_factory=list)
    reviewer_id: Optional[str] = None
    reviewer_notes: Optional[str] = None
    reviewed_at_utc: Optional[str] = None
    reviewed_at_ist: Optional[str] = None


class NodeTelemetry(BaseModel):
    node_name: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model_used: Optional[str] = None
    fallback_triggered: bool = False
    estimated_cost_usd: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class UnderwritingDecision(BaseModel):
    thread_id: str
    timestamp_utc: str
    timestamp_ist: str
    submission_channel: str
    policy_version: str = "2026.12"
    case_reference: str
    applicant_name: str
    final_decision: Literal[
        "APPROVED",
        "APPROVED_WITH_CONDITIONS",
        "REFER_PENDING_HITL",
        "REJECTED",
        "INSUFFICIENT_DATA",
    ]
    ltv_pct: Optional[float] = None
    stressed_rate_pct: Optional[float] = None
    calculated_icr_pct: Optional[float] = None
    required_icr_pct: Optional[float] = None
    ci_coverage_ratio: Optional[float] = None

    guardrail_audit: GuardrailAudit
    hitl_checkpoint: HitlCheckpoint
    risk_flags: List[RiskFlag] = Field(default_factory=list)
    documents: DocumentChecklist = Field(default_factory=DocumentChecklist)
    recommendations_and_actions: List[str] = Field(default_factory=list)
    retrieved_rules: List[Dict[str, float | str]] = Field(default_factory=list)
    cited_rules: List[str] = Field(default_factory=list)
    underwriter_commentary: str = ""
    node_telemetry: List[NodeTelemetry] = Field(default_factory=list)
    total_latency_ms: int = 0
    total_tokens: int = 0
    total_estimated_cost_usd: float = 0.0
    any_fallback_triggered: bool = False


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    broker_notes: str = Field(..., min_length=30, max_length=15000)
    submission_channel: Literal["broker_portal", "email_ingest", "api_partner"] = "api_partner"
    auto_approve_refers: bool = False


class HitlApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer_id: str = Field(..., min_length=3, max_length=120)
    decision: Literal["APPROVE", "REJECT"]
    reviewer_notes: str = Field(..., min_length=5, max_length=2000)