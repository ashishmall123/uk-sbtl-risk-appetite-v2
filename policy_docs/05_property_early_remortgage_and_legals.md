# Policy 05: Property Types, EPC Standards, Early Remortgage & Legal Panel Rules

## RULE_PROP_01: Acceptable Property Types & Tenure
- **Acceptable Property Types:**
  - Single residential investment units (houses and purpose-built/converted flats).
  - Houses in Multiple Occupation (HMOs) up to **6 bedrooms** (experienced landlords with 12+ months letting history only).
  - Multi-Unit Freehold Blocks (MUFBs) up to **4 self-contained units** (experienced landlords with 6+ months letting history only).
- **Tenure Rules:** Freehold and acceptable Leasehold flats are permitted; however, **leasehold houses / non-standard flat leaseholds** or properties outside standard residential investment occupancy are **Hard Decline (OUT_OF_APPETITE)** unless explicitly approved under criteria.

## RULE_PROP_02: Minimum Energy Performance Certificate (EPC) Rating
- **Minimum Acceptable Rating:** Properties must hold a valid **EPC rating of E or above** (A, B, C, D, or E).
- **Hard Decline (OUT_OF_APPETITE):** Any property with an **EPC rating below E (i.e., F or G)** cannot legally be let under UK Minimum Energy Efficiency Standards (MEES) and is an automatic **Hard Decline (OUT_OF_APPETITE)**.
- **Green Product Eligibility:** Properties rated **EPC A, B, or C** qualify for preferential green 2-year fixed product tiers.

## RULE_PROP_03: Purchase Seller Ownership & New-Build Flag
- **6-Month Seller Ownership Rule (Purchases):** On all purchase applications, the vendor/seller must have owned the property for a **minimum of 6 months** prior to application.
- **New-Build Property Flag (`PROP_NEWBUILD_1YR_FLAG`):** If the property was **built or converted within the last 1 year**, raise an Amber Referral to verify new-build warranty, builder incentive caps (max 5% financial incentives), and new-build flat LTV limits.

## RULE_PROP_04: Early / Day-1 Remortgage Rules (< 6 Months Ownership)
- Remortgage applications where the applicant has owned the property for **less than 6 months** can only be considered from day one if the applicant will have owned the property for a **minimum of 1 month prior to completion** AND meets one of three strict exceptions:
  1. **Inherited Property:** Acquired following the death of the previous owner, evidenced by a **Grant of Probate**.
  2. **Bridging Finance Exit:** Replacing existing bridging finance, evidenced by a copy of the **bridging facility agreement**.
  3. **Arm's-Length Purchase:** Purchased via an arm's-length transaction (e.g., auction or estate agent), evidenced by a **TR1 form** (or Disposition in Scotland, or original solicitor confirmation letter if a new lease was created) at application, with **Land Registry title registration** completed prior to offer/completion.
- **HMO / MUFB Early Remortgage Cap:** For HMOs and MUFBs owned between 1 and 6 months, maximum lending is capped at the bridging redemption figure plus documented improvement costs (or lower of purchase price + improvements vs. market value if bought with cash).
- **Prohibited Remortgage Purposes:** Remortgages with additional borrowing are **Hard Decline (OUT_OF_APPETITE)** if used to pay overdue income/corporation tax, clear poorly maintained debts, or inject capital into an ailing business.

## RULE_PROP_05: Conveyancing, Legal Fee Incentives & Solicitor Panel Rules
- **Legal Fee Incentives (SBTL Channel):**
  - **Purchases:** Free or assisted legal fees are **never available** on purchase transactions; the borrower is liable for all conveyancing costs.
  - **Remortgages:** **Assisted Legal Fees** are available exclusively on **Company BTL Remortgages** (lender appoints its own solicitor to act for the bank, with optional dual representation for an additional fee). Individual SBTL remortgages do not receive free legals and must instruct a panel-eligible solicitor.
- **Borrower-Appointed Solicitor Requirements (`LEGAL_SOLICITOR_CHECK`):**
  - Where the borrower instructs their own conveyancer for dual representation, the firm must be registered with the **Law Society (SRA)** or **Council for Licensed Conveyancers (CLC)** and listed on **Lender Exchange**.
  - **Mandatory Panel Standards:**
    1. Minimum of **2 SRA-approved managers** or **2 CLC-authorised managers**.
    2. **Conveyancing Quality Scheme (CQS)** accreditation (for solicitors).
    3. Minimum **£2,000,000 (£2m) Professional Indemnity (PI)** insurance cover.