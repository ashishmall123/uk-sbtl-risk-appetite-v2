# Policy 01: Basic Product Parameters, Loan Limits & Portal Routing

## RULE_PROD_01: Permitted Loan Purpose & Repayment Types
- Permitted transaction purposes are **Purchase** and **Remortgage** only.
- Permitted repayment methods are **Interest-Only** and **Capital & Interest (Repayment)**.
- Multi-property applications cannot mix Purchase and Remortgage transactions on a single account.

## RULE_PROD_02: Loan Size & Term Boundaries
- **Minimum Loan Amount:** £25,000 across all products.
- **Minimum Mortgage Term:** 6 years.
- **Maximum Mortgage Term:** 40 years.
- Any application below £25,000, under 6 years, or over 40 years is an automatic **Hard Decline (OUT_OF_APPETITE)**.

## RULE_PROD_03: Standard LTV & Maximum Loan Tiers
- **Single Residential Investment Unit:**
  - Up to **80% LTV**: Maximum loan £500,000.
  - Up to **75% LTV**: Maximum loan £1,000,000 (£1m).
- **HMO (up to 6 bedrooms) & Multi-Unit Freehold (MUFB, up to 4 units):**
  - Up to **75% LTV**: Maximum loan £1,500,000 (£1.5m).
  - Up to **65% LTV**: Maximum loan £2,000,000 (£2m).
- **Multi-Property Portfolio Applications (2 to 30 properties on one account):**
  - Up to **75% LTV**: Maximum portfolio lending £5,000,000 (£5m).
  - Up to **65% LTV**: Portfolio lending between £5,000,001 and £10,000,000 (£10m) — requires Relationship Manager / Credit Committee referral above £5m.

## RULE_PROD_04: Product Term Selection (2-Year vs 5-Year Fixed)
- Standard fixed-rate product terms are **2-Year Fixed** (or 2-Year Discount off AMR) and **5-Year Fixed**.
- Product selection directly determines the stressed interest rate applied in affordability testing (see Policy 08).

## RULE_PROD_05: Specialist BTL (SBTL) vs. Residential Portal Eligibility
- The Specialist BTL (SBTL) channel covers Companies/SPVs, LLPs, Partnerships, Sole Traders, Multi-Property Portfolios, HMOs, MUFBs, Individual applications with 3 to 6 applicants, and 1 to 2 Individual applicants applying via the Specialist BTL route (such as Portfolio Landlords with 4+ properties).
- **Informational Routing Note (`ROUTING_INFO_DUAL_CHANNEL`):** If an application is submitted by **1 or 2 Individual applicants** for a **Single Residential Unit** with **fewer than 4 total BTL properties**, flag `ROUTING_INFO: Also eligible via Residential Portal (eligible for Free Legals on remortgage)`.