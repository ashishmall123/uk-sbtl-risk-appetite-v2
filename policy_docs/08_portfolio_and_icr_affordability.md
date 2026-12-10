# Policy 08: Portfolio Landlords, Stressed Interest Rates & ICR Affordability

## RULE_PORT_01: Portfolio Landlord Definition & Documentation Tiers
- **Portfolio Landlord Threshold:** Any applicant (individual or corporate) holding **4 or more mortgaged Buy-to-Let properties** in total across all lenders upon completion is classified as a **Portfolio Landlord**.
- **Tier 1 — 4 to 10 Mortgaged BTL Properties (`PORT_DOCS_TIER1`):**
  - Mandatory documents: Full **Property Portfolio Schedule** and a **Business Plan**.
- **Tier 2 — 11 or More Mortgaged BTL Properties (`PORT_DOCS_TIER2`):**
  - Mandatory documents: Full **Property Portfolio Schedule**, **Business Plan**, **12-Month Cashflow Forecast Statement**, and a **Statement of Assets and Liabilities (A&L)**.
- Missing mandatory portfolio documents trigger an automatic `INSUFFICIENT_DATA` / packaging referral until supplied.

## RULE_PORT_02: Stressed Interest Rate Rules
- **2-Year Fixed & 2-Year Discount Products:**
  - Stressed Interest Rate = **Higher of `(Pay Rate + 2.00%)` or `5.50%`**.
- **5-Year Fixed Products:**
  - Stressed Interest Rate = **Higher of `(Pay Rate)` or `4.00%`**.
- **Background Portfolio Properties:**
  - All existing mortgaged background BTL properties are stress-tested at a flat **`5.00%`** interest rate.

## RULE_PORT_03: Minimum Interest Cover Ratio (ICR) Hurdles
- **Single Residential Investment Property & Multi-Unit Freehold Block (MUFB):**
  - **125% ICR Minimum:** Limited Companies (SPVs / Trading) **OR** Individual **Basic-Rate Taxpayers**.
  - **140% ICR Minimum:** Individual **Higher-Rate or Additional-Rate Taxpayers**.
- **Houses in Multiple Occupation (HMO):**
  - **130% ICR Minimum:** Limited Companies **OR** Individual **Basic-Rate Taxpayers**.
  - **145% ICR Minimum:** Individual **Higher-Rate or Additional-Rate Taxpayers**.
- **Formula:** `ICR (%) = (Annual Gross Rental Income / Annual Stressed Interest Payment) × 100`.
- Any subject property failing its applicable minimum ICR hurdle is an automatic **Hard Decline (OUT_OF_APPETITE)** unless loan size is reduced to pass.

## RULE_PORT_04: Capital & Interest (Repayment) Dual Affordability Test
- Where the requested repayment method is **Capital & Interest (Repayment)** rather than Interest-Only, the application must pass **both** tests at the applicable stressed interest rate:
  1. **Standard Interest-Only ICR Test:** Gross rent must meet the applicable `125%` / `140%` (or `130%` / `145%` HMO) hurdle calculated on an interest-only basis.
  2. **100% Repayment Coverage Test:** Gross monthly rent must equal at least **`100%` (`1.00x`)** of the actual monthly **Capital + Interest** payment calculated at the stressed rate.

## RULE_PORT_05: Income Verification for Basic-Rate Taxpayers & Experienced Landlords
- **Basic-Rate Taxpayer Verification (`INC_BASIC_RATE_VERIFY`):** Where an individual applicant claims the lower `125%` (or `130%` HMO) ICR hurdle as a basic-rate taxpayer, income verification is mandatory to confirm that total gross annual income (earned income plus gross rental income) remains within the applicable UK/Scottish basic-rate tax threshold.
- **Accepted Income Evidence:**
  - **Employed:** Latest monthly payslip prior to application (showing at least 3 months' year-to-date earnings).
  - **Self-Employed:** Latest HMRC tax calculation (**SA302** / Tax Year Overview).
  - **Pension Income:** Latest annual or monthly pension statement.
- **Experienced Landlords (Higher-Rate / Corporate):** Formal payslip/SA302 verification is not required for standard `140%` / `125%` corporate cases, though applicants must demonstrate sufficient income to cover ongoing personal expenditure.