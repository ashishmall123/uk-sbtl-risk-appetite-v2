import math
import os
import random
import time
from typing import List, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types

from src.schemas import (
    ApplicationFacts,
    DocumentChecklist,
    NodeTelemetry,
    PolicyChunk,
    RiskFlag,
)

load_dotenv()

PRIMARY_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODEL = "gemini-3.5-flash-lite"

COMMENTARY_SYSTEM_PROMPT = """You are a Senior UK Specialist Buy-to-Let (SBTL) Credit Underwriter writing an executive credit memo.
Write a crisp, factual, 4-section underwriting commentary grounded strictly in the provided deterministic metrics, risk flags, and retrieved policy chunks.

REQUIRED SECTIONS (use exact Markdown headings):
### 1. Executive Decision & Deal Overview
### 2. Affordability & Stress-Test Analysis
### 3. Policy Exceptions, Risk Flags & Mitigants
### 4. Mandatory Packaging & Pre-Offer Conditions

STRICT GROUNDING RULES:
1. Cite policy rules inline using exact square-bracket tags like [RULE_PORT_01] ONLY from the Retrieved Policy Context provided.
2. Never invent or cite any rule ID that is not explicitly present in the Retrieved Policy Context.
3. Never recalculate or alter the deterministic LTV, Stressed Rate, ICR, C&I Coverage, or Final Decision supplied to you.
"""


class AppetiteEngine:
    """Deterministic UK SBTL underwriting engine + grounded LLM commentary generator."""

    def __init__(self):
        self.client = genai.Client(
            api_key=os.getenv("GEMINI_API_KEY"),
            http_options=types.HttpOptions(timeout=30000),
        )

    @staticmethod
    def _calculate_annual_ci_payment(principal: float, annual_rate_pct: float, term_years: int) -> float:
        r = (annual_rate_pct / 100.0) / 12.0
        n = term_years * 12
        if r <= 0 or n <= 0:
            return principal / max(1, term_years)
        monthly_pmt = principal * (r * math.pow(1 + r, n)) / (math.pow(1 + r, n) - 1)
        return monthly_pmt * 12.0

    def evaluate_deterministic(
        self, facts: ApplicationFacts
    ) -> Tuple[
        str,
        Optional[float],
        Optional[float],
        Optional[float],
        Optional[float],
        Optional[float],
        List[RiskFlag],
        DocumentChecklist,
        List[str],
        List[str],
    ]:
        """Runs deterministic UK SBTL policy & math checks before RAG commentary."""
        flags: List[RiskFlag] = []
        completed_docs: List[str] = []
        pending_docs: List[str] = []
        actions: List[str] = []
        hitl_reasons: List[str] = []

        # 1. Completeness / Abstention Gate
        missing_core = []
        if not facts.loan_amount or facts.loan_amount <= 0:
            missing_core.append("loan_amount")
        if not facts.property_value or facts.property_value <= 0:
            missing_core.append("property_value")
        if not facts.monthly_rent or facts.monthly_rent <= 0:
            missing_core.append("monthly_rent")
        if facts.pay_rate_pct is None or facts.pay_rate_pct <= 0:
            missing_core.append("pay_rate_pct")

        if missing_core:
            flags.append(
                RiskFlag(
                    severity="REFER",
                    rule_id="RULE_GEN_01",
                    message=f"Mandatory underwriting inputs missing: {', '.join(missing_core)}.",
                )
            )
            for field in missing_core:
                pending_docs.append(f"Confirmation of {field.replace('_', ' ')} [RULE_GEN_01]")
            actions.append(f"Issue broker clarification request for missing fields: {', '.join(missing_core)}.")
            return (
                "INSUFFICIENT_DATA",
                None,
                None,
                None,
                None,
                None,
                flags,
                DocumentChecklist(completed=completed_docs, pending_to_request=pending_docs),
                actions,
                hitl_reasons,
            )

        # 2. Core Financial Math
        ltv_pct = round((facts.loan_amount / facts.property_value) * 100.0, 2)

        if facts.product_type == "5_Year_Fixed":
            stressed_rate_pct = round(max(facts.pay_rate_pct, 5.50), 2)
        else:
            stressed_rate_pct = round(max(facts.pay_rate_pct + 2.00, 6.50), 2)

        required_icr_pct = 125.0 if facts.borrower_type in ("Limited_Company_SPV", "LLP") else 140.0
        if facts.property_type in ("HMO_Large", "MUFB"):
            required_icr_pct = max(required_icr_pct, 145.0)

        annual_rent = facts.monthly_rent * 12.0
        stressed_annual_interest = facts.loan_amount * (stressed_rate_pct / 100.0)
        calculated_icr_pct = round((annual_rent / stressed_annual_interest) * 100.0, 2)

        ci_coverage_ratio: Optional[float] = None
        if facts.repayment_type == "Capital_And_Interest":
            term = facts.loan_term_years or 25
            annual_ci_pmt = self._calculate_annual_ci_payment(facts.loan_amount, stressed_rate_pct, term)
            ci_coverage_ratio = round((annual_rent / annual_ci_pmt) * 100.0, 2)

        # 3. LTV & Affordability Policy Checks
        max_ltv = 75.0 if facts.property_type in ("HMO_Large", "MUFB") else 80.0
        if ltv_pct > max_ltv:
            flags.append(
                RiskFlag(
                    severity="KNOCKOUT",
                    rule_id="RULE_PROD_03",
                    message=f"Requested LTV ({ltv_pct:.2f}%) exceeds maximum policy cap ({max_ltv:.0f}%).",
                )
            )

        if calculated_icr_pct < required_icr_pct:
            flags.append(
                RiskFlag(
                    severity="KNOCKOUT",
                    rule_id="RULE_PORT_03",
                    message=(
                        f"Stressed ICR ({calculated_icr_pct:.2f}% at {stressed_rate_pct:.2f}%) "
                        f"falls below mandatory {required_icr_pct:.0f}% hurdle."
                    ),
                )
            )

        if ci_coverage_ratio is not None:
            if ci_coverage_ratio < 100.0:
                flags.append(
                    RiskFlag(
                        severity="KNOCKOUT",
                        rule_id="RULE_PORT_04",
                        message=f"Capital & Interest stressed coverage ({ci_coverage_ratio:.2f}%) is below 100.0% minimum.",
                    )
                )
            else:
                flags.append(
                    RiskFlag(
                        severity="INFO",
                        rule_id="RULE_PORT_04",
                        message=f"Capital & Interest repayment selected; dual 100% stressed coverage met ({ci_coverage_ratio:.2f}%).",
                    )
                )

        # 4. Property & EPC Checks
        if facts.epc_rating in ("F", "G"):
            flags.append(
                RiskFlag(
                    severity="KNOCKOUT",
                    rule_id="RULE_PROP_02",
                    message=f"EPC Rating {facts.epc_rating} is ineligible; minimum Band E required.",
                )
            )
        elif facts.epc_rating:
            completed_docs.append(f"Valid EPC Certificate (Band {facts.epc_rating} — meets Band E minimum) [RULE_PROP_02]")
        else:
            pending_docs.append("Valid EPC Certificate confirming Band E or higher [RULE_PROP_02]")

        if facts.tenure == "Leasehold" and facts.remaining_lease_years is not None:
            if facts.remaining_lease_years < 85:
                flags.append(
                    RiskFlag(
                        severity="KNOCKOUT",
                        rule_id="RULE_PROP_03",
                        message=f"Remaining lease term ({facts.remaining_lease_years} yrs) is below 85-year minimum.",
                    )
                )
            else:
                completed_docs.append(
                    f"Leasehold Remaining Term Check ({facts.remaining_lease_years} years — exceeds 85-year minimum) [RULE_PROP_03]"
                )

        # 5. Early Remortgage (<6 Months Ownership) Exception & HITL Trigger
        if facts.loan_purpose in ("Remortgage", "Capital_Raising_Remortgage") and facts.months_owned is not None:
            if facts.months_owned < 6:
                if facts.early_remortgage_reason in ("Inherited_Probate", "Refurbishment_Uplift", "Cash_Purchase_Refinance"):
                    msg = (
                        f"Early remortgage (<6 months ownership; owned {facts.months_owned}m) permitted under "
                        f"'{facts.early_remortgage_reason}' exception subject to documentary proof & HITL sign-off."
                    )
                    flags.append(RiskFlag(severity="REFER", rule_id="RULE_PROP_04", message=msg))
                    hitl_reasons.append(f"<6-Month Ownership Exception ({facts.early_remortgage_reason}) [RULE_PROP_04]")
                    if facts.early_remortgage_reason == "Inherited_Probate":
                        pending_docs.append("Grant of Probate & Land Registry TR1 confirming inheritance [RULE_PROP_04]")
                    else:
                        pending_docs.append(f"Documentary evidence supporting {facts.early_remortgage_reason} [RULE_PROP_04]")
                else:
                    flags.append(
                        RiskFlag(
                            severity="KNOCKOUT",
                            rule_id="RULE_PROP_04",
                            message=f"Property owned {facts.months_owned} months (<6m minimum) with no eligible exception.",
                        )
                    )

        # 6. Portfolio Landlord Tier 1 (4-10) & Tier 2 (11+)
        btl_count = facts.existing_btl_count or 0
        if btl_count >= 4:
            tier = "Tier 2 (11+ properties)" if btl_count >= 11 else "Tier 1 (4-10 properties)"
            flags.append(
                RiskFlag(
                    severity="CONDITION",
                    rule_id="RULE_PORT_01",
                    message=f"Portfolio Landlord {tier} triggered ({btl_count} existing mortgaged BTL properties).",
                )
            )
            pending_docs.append(f"Full Property Portfolio Schedule covering all {btl_count} BTL units [RULE_PORT_01]")
            pending_docs.append("Landlord Business Plan (mandatory for 4+ BTL properties) [RULE_PORT_01]")
            if btl_count >= 11:
                pending_docs.append("12-Month Portfolio Cashflow Forecast (mandatory for Tier 2: 11+ units) [RULE_PORT_01]")
                pending_docs.append("Statement of Assets & Liabilities (mandatory for Tier 2: 11+ units) [RULE_PORT_01]")

        # 7. Credit & Solicitor Checks
        if facts.bankruptcy_or_iva or (facts.ccj_count_36m and facts.ccj_count_36m > 0):
            flags.append(
                RiskFlag(
                    severity="KNOCKOUT",
                    rule_id="RULE_CRED_01",
                    message="Adverse credit history (CCJ / Bankruptcy / IVA) breaches clean credit policy.",
                )
            )
        elif facts.ccj_count_36m == 0:
            completed_docs.append("Credit Conduct Declaration (0 CCJs/defaults reported) [RULE_CRED_01]")

        if facts.solicitor_on_lender_exchange is False:
            flags.append(
                RiskFlag(
                    severity="REFER",
                    rule_id="RULE_CRED_03",
                    message="Acting solicitor is not registered on Lender Exchange; separate representation required.",
                )
            )
            hitl_reasons.append("Non-Panel Solicitor Referral [RULE_CRED_03]")
        elif facts.solicitor_on_lender_exchange is True:
            sol_name = facts.solicitor_name or "Acting Solicitor"
            completed_docs.append(f"Solicitor Panel Verification ({sol_name} on Lender Exchange) [RULE_CRED_03]")

        # 8. Final Deterministic Verdict & Next Actions
        has_knockout = any(f.severity == "KNOCKOUT" for f in flags)
        has_refer = any(f.severity == "REFER" for f in flags)
        has_condition = any(f.severity == "CONDITION" for f in flags) or len(pending_docs) > 0

        if has_knockout:
            verdict = "REJECTED"
            actions.append("Issue formal decline notice to broker detailing policy knockout reason(s) above.")
        elif has_refer:
            verdict = "REFER_PENDING_HITL"
            actions.append("Escalate file to Senior Underwriter HITL queue for exception sign-off.")
        elif has_condition:
            verdict = "APPROVED_WITH_CONDITIONS"
            actions.append(f"Proceed to formal packaging; request {len(pending_docs)} pending pre-offer document(s).")
            actions.append("Instruct RICS panel valuer to verify market valuation and passing/market rent.")
            actions.append("Instruct panel solicitor to verify title, lease terms, and SPV/corporate charges.")
        else:
            verdict = "APPROVED"
            actions.append("Proceed directly to formal mortgage offer issuance; all policy criteria satisfied.")

        return (
            verdict,
            ltv_pct,
            stressed_rate_pct,
            calculated_icr_pct,
            required_icr_pct,
            ci_coverage_ratio,
            flags,
            DocumentChecklist(completed=completed_docs, pending_to_request=pending_docs),
            actions,
            hitl_reasons,
        )

    def generate_commentary(
        self,
        facts: ApplicationFacts,
        final_decision: str,
        ltv_pct: Optional[float],
        stressed_rate_pct: Optional[float],
        calculated_icr_pct: Optional[float],
        required_icr_pct: Optional[float],
        ci_coverage_ratio: Optional[float],
        flags: List[RiskFlag],
        retrieved_chunks: List[PolicyChunk],
    ) -> Tuple[str, NodeTelemetry]:
        """Generates grounded 4-part underwriter credit commentary citing retrieved policy rules."""
        start_time = time.perf_counter()

        policy_context = "\n\n".join(
            f"[{c.rule_id}] ({c.heading}):\n{c.content}" for c in retrieved_chunks
        ) or "No external policy chunks retrieved."

        flags_block = "\n".join(f"- [{f.severity}] ({f.rule_id}) {f.message}" for f in flags) or "None"

        prompt = f"""DETERMINISTIC UNDERWRITING SUMMARY:
- Case Reference: {facts.case_reference or 'UNSPECIFIED'}
- Applicant: {facts.applicant_name or 'UNSPECIFIED'} ({facts.borrower_type or 'Borrower'})
- Final Decision: {final_decision}
- Loan Amount: £{facts.loan_amount:,.2f} | Valuation: £{facts.property_value:,.2f} | LTV: {ltv_pct:.2f}%
- Pay Rate: {facts.pay_rate_pct:.2f}% | Stressed Rate: {stressed_rate_pct:.2f}%
- Calculated ICR: {calculated_icr_pct:.2f}% (Required Hurdle: {required_icr_pct:.0f}%)
- C&I Coverage Ratio: {f'{ci_coverage_ratio:.2f}%' if ci_coverage_ratio is not None else 'N/A (Interest-Only)'}

RISK FLAGS:
{flags_block}

RETRIEVED POLICY CONTEXT (Cite ONLY rule IDs listed below):
{policy_context}
"""

        models_to_try = [PRIMARY_MODEL, PRIMARY_MODEL, FALLBACK_MODEL]
        last_error: Exception | None = None

        for attempt, model_name in enumerate(models_to_try):
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=COMMENTARY_SYSTEM_PROMPT,
                        temperature=0.0,
                        max_output_tokens=1400,
                    ),
                )
                latency_ms = int((time.perf_counter() - start_time) * 1000)
                usage = getattr(response, "usage_metadata", None)
                prompt_tokens = getattr(usage, "prompt_token_count", 0) or 0
                completion_tokens = getattr(usage, "candidates_token_count", 0) or 0

                telemetry = NodeTelemetry(
                    node_name="Node 5 (Commentary)",
                    latency_ms=latency_ms,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    model_used=model_name,
                )
                return response.text.strip(), telemetry

            except Exception as exc:
                last_error = exc
                if attempt < len(models_to_try) - 1:
                    time.sleep((2 ** attempt) + random.uniform(0.1, 0.5))

        raise RuntimeError(f"Commentary generation failed: {last_error}")
