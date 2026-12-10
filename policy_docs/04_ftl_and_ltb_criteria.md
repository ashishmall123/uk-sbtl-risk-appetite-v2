# Policy 04: First-Time Landlord (FTL) & Let-to-Buy (LTB) Criteria

## RULE_FTL_01: Definition of First-Time vs. Experienced Landlord
- **Experienced Landlord:** An applicant who has actively let a residential investment property for a **minimum of 6 months** (or a **minimum of 12 months** for HMO applications).
- **First-Time Landlord (FTL):** Any applicant who does not meet the 6-month letting experience threshold.
- **Cooldown Period:** A minimum of **6 months** must elapse following a completed FTL mortgage before the applicant can submit a subsequent BTL application.

## RULE_FTL_02: First-Time Landlord (FTL) Hard Caps & Eligibility
- **Maximum Loan Size:** **£500,000** (applications above £500,000 are **Hard Decline / OUT_OF_APPETITE**).
- **Maximum LTV:** **75% LTV** (applications above 75% LTV are **Hard Decline / OUT_OF_APPETITE**).
- **Minimum Age:** **25 years** at the time of application (applicants under 25 are **Hard Decline / OUT_OF_APPETITE**).
- **Minimum Personal Income:** **£25,000** gross annual income, which must be verified via latest payslip (with 3-month YTD), SA302 tax return, or latest pension statement.
- **Owner-Occupier History:** The applicant must have been an **owner-occupier for at least 12 months** prior to application.
- **Joint Applications:** Where both applicants are First-Time Landlords, at least one applicant must satisfy all FTL eligibility criteria.

## RULE_FTL_03: First-Time Landlord Property Type Restriction
- **Single Residential Dwelling Only:** First-Time Landlords are restricted strictly to **single dwelling residential investment properties**.
- **Hard Decline (OUT_OF_APPETITE):** Any First-Time Landlord applying for a **House in Multiple Occupation (HMO)**, **Multi-Unit Freehold Block (MUFB)**, or **Multi-Property Portfolio** facility.

## RULE_LTB_01: Let-to-Buy (LTB) Experienced Landlord Requirement
- **Definition:** Let-to-Buy (Let-to-Move) is the refinance of an applicant's current main residential property onto a Buy-to-Let mortgage while moving to an alternative main residence.
- **Experienced Landlord Mandate:** Let-to-Buy is **only available to Experienced Landlords**.
- **Hard Decline (OUT_OF_APPETITE):** If the applicant is both a **First-Time Landlord (`is_ftl == True`)** and applying for **Let-to-Buy (`is_ltb == True`)**, automatically decline (`OUT_OF_APPETITE`).

## RULE_LTB_02: Let-to-Buy Limits, Alternative Residence & Consumer BTL
- **Maximum Loan & LTV:** Maximum loan size **£1,000,000 (£1m)** and maximum **75% LTV**.
- **Alternative Residence Proof:** The applicant must confirm they will no longer occupy the security property as their main residence and must provide the **full address of their alternative residential accommodation** along with the rationale for the move (`LTB_ALT_RESIDENCE_CHECK`).
- **Additional Borrowing / Consumer BTL:** Consumer Buy-to-Let is acceptable; any capital raising on an LTB that does not directly fund the purchase of the new main residence requires case-by-case underwriter referral.