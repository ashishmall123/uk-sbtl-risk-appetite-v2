# Policy 03: Corporate Entities, SPV Structures & Governance

## RULE_CORP_01: Registration Jurisdiction & Companies House Status
- All corporate entities (Private Limited Companies, Day-1 SPVs, LLPs, Partnerships, and Family Investment Companies) must be registered and/or based in the **United Kingdom, the Isle of Man, or the Channel Islands**.
- Newly incorporated companies and Day-1 SPVs are acceptable, provided they are formally registered on **Companies House** prior to application.
- **Hard Decline (OUT_OF_APPETITE):** Any company showing a Companies House status of **Dissolved**, **In Liquidation**, **Struck Off**, or registered outside the UK/IoM/Channel Islands.

## RULE_CORP_02: Layered SPVs & Trusts Prohibition
- **UK Parent Holding Companies:** Acceptable with layered SPV structures (no limit on the number of layers), provided the broker supplies the complete corporate ownership structure and a detailed shareholding breakdown in the application notes.
- **Family Investment Companies:** Acceptable where shareholders are family members managing/preserving family wealth.
- **Trusts Prohibition:** **Trusts are not acceptable** anywhere within the corporate ownership structure (**Hard Decline / OUT_OF_APPETITE**).

## RULE_CORP_03: Mandatory Applicants, >=25% Shareholders & UK UBOs
- Corporate applications must include:
  - **All Directors** (regardless of shareholding percentage)
  - **All LLP Members** or **Partners**
  - **All individuals holding 25% or more (`>= 25%`) shareholding**
- **UK Residency Requirement:** All directors, LLP members, partners, and Ultimate Beneficial Owners (UBOs) must be **UK-based**.
- Any application omitting a director or a `>= 25%` shareholder, or involving a non-UK-based UBO, is flagged/declined until rectified.

## RULE_CORP_04: SIC Code & Property Business Activity Check
- SPVs and property companies are expected to hold property-related Companies House SIC codes (e.g., `68100`, `68209`, `68320`) or operate as an established trading/family investment company.
- **Amber Referral (`CORP_SIC_FLAG`):** If the company's registered SIC code is unrelated to property or investment holding, flag for underwriter review to confirm trading liabilities and ring-fencing.

## RULE_CORP_05: Personal Guarantees (PGs) & Independent Legal Advice (ILA)
- **Personal Guarantees (PGs)** are mandatory from **all Directors** (regardless of shareholding) and all UK-based shareholders holding **25% or more (`>= 25%`)**.
- **Independent Legal Advice (ILA)** is required for all Personal Guarantees unless a formal ILA waiver is approved.

## RULE_CORP_06: Director Insolvency History & Recent Resignations
- **3-Year Corporate Insolvency Knockout:** No director may have held a directorship in any company subject to **Creditors' Voluntary Liquidation (CVL), Compulsory Liquidation, Administration Orders, Winding-Up Orders, or Receiverships** within the **last 3 years** (**Hard Decline / OUT_OF_APPETITE**).
- **12-Month Director Resignation Flag (`CORP_DIR_RESIGNED_FLAG`):** If any director has resigned from the applicant company within the **last 12 months**, raise an Amber Referral to verify the reason for exit and confirm no hidden adverse credit or shadow-director risk.

## RULE_CORP_07: Debenture Requirement (£1.2m+ HMO / MUF Lending)
- Where the applicant is a **Limited Company** and total lending on **HMO or Multi-Unit Freehold (MUF)** properties reaches **£1,200,000 (£1.2m) or more**, the lender reserves the right to require a **Debenture** over the company (`CORP_DEBENTURE_REQUIRED` condition).