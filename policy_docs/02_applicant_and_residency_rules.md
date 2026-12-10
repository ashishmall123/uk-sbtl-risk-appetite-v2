# Policy 02: Applicant Eligibility, Age Limits, Residency & KYC

## RULE_APPL_01: Permitted Applicant Types & Maximum Count
- **Individual Applicants:** Maximum of **6 individual applicants** on Specialist Buy-to-Let (SBTL) applications (note: 1–2 individuals on a single residential unit are eligible on both SBTL and the Residential Portal; see `RULE_PROD_05`).
- **Non-Corporate Business Entities:** Sole traders, Partnerships, and Limited Liability Partnerships (LLPs) are acceptable.
- **Corporate Entities:** Private Limited Companies—including new company incorporations, Day-1 Special Purpose Vehicles (SPVs), UK-based parent holding companies with layered SPV structures, and Family Investment Companies—are acceptable (see Policy 03 for governance rules).
- **Employment Status:** All individual applicants must be either **employed, self-employed, or in receipt of pension income**.

## RULE_APPL_02: Minimum & Maximum Age Boundaries
- **Minimum Age (Standard / Experienced Landlords):** **21 years** at the time of application.
- **Minimum Age (First-Time Landlords):** **25 years** at the time of application.
- **Corporate Director Under-21 Exception:** Applications where a company director is under 21 can only be referred if no director is under **18 years** and the remaining directors meet the minimum age requirement with evidenced business experience.
- **Maximum Age (Individual Landlords):** **85 years at the end of the mortgage term**.
- **Maximum Age (Corporate Entities):** No upper age cap for Limited Companies, LLPs, or established professional partnerships, provided at least one principal director/partner meets the minimum age and demonstrates ongoing capability to run the business.
- Any individual applicant under 21 (or under 25 if FTL) or exceeding age 85 at term end is an automatic **Hard Decline (OUT_OF_APPETITE)**.

## RULE_APPL_03: UK Residency & Immigration Status
- **2-Year UK Residency Rule:** All applicants must have been continuously resident in the UK for the **last 2 years**.
- **UK & Republic of Ireland Nationals:** Acceptable with no additional immigration documentation required.
- **EU / EEA Nationals:** Acceptable with **Settled Status**, **Pre-Settled Status**, Biometric Residence Permit (BRP), Certificate of Naturalisation, or a Home Office **eVisa / Share Code** confirming settled status or Indefinite Leave to Remain (ILR).
- **Rest of World Nationals:** Acceptable only with Indefinite Leave to Enter/Remain (ILR), Right of Abode, 'No Time Limit' BRP, Certificate of Naturalisation, or an **eVisa / Share Code** confirming settled status or ILR.
- **Corporate UBO Residency:** For corporate applications, all directors, LLP members, partners, and ultimate beneficial owners (UBOs) must be **UK-based**.

## RULE_APPL_04: Hard Residency & Legal Exclusions
- **Work eVisas:** **Not acceptable** for confirming residency (**Hard Decline / OUT_OF_APPETITE**).
- **Expatriates & Diplomatic Immunity:** UK nationals not resident in the UK (expats) and applicants with diplomatic immunity are **not acceptable** (**Hard Decline / OUT_OF_APPETITE**).
- **Power of Attorney (PoA):** Applications submitted under a Power of Attorney are **not accepted** (**Hard Decline / OUT_OF_APPETITE**).

## RULE_APPL_05: Voter's Roll & Current Address Verification
- Applicants should be registered on the **electoral (voter's) roll at their current residential address**.
- **Referral Flag:** If an applicant is not registered on the voter's roll at their current address (or if a non-UK national with valid settled/pre-settled status is ineligible to vote), flag `KYC_VOTERS_ROLL_ALERT` for secondary proof-of-address verification.