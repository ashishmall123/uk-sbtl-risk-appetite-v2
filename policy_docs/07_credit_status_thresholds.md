# Policy 07: Adverse Credit Thresholds & Insolvency Knockouts

## RULE_CRED_01: County Court Judgements (CCJs) & Scottish Decrees
- **CCJs / Sheriff Court:** **0 recorded in the last 36 months**. Any CCJ registered within the past 36 months is an automatic **Hard Decline (OUT_OF_APPETITE)**.
- **Scottish Decrees:** **None active in the last 36 months over £500**. Any active Decree exceeding £500 within the past 36 months is an automatic **Hard Decline (OUT_OF_APPETITE)**.

## RULE_CRED_02: Mortgage & Secured Loan Arrears
- **0 arrears** permitted in the **last 3 months**.
- Maximum **1 missed payment** (worst status `1`) in the **last 12 months**.
- Maximum **2 missed payments** (worst status `2`) in the **last 24 months**.
- Any mortgage or secured loan arrears in the last 3 months, or exceeding status 1 in 12 months / status 2 in 24 months, is an automatic **Hard Decline (OUT_OF_APPETITE)**.

## RULE_CRED_03: Unsecured Loan Arrears & New Unsecured Credit
- **Unsecured Arrears:** **0 arrears** in the **last 3 months**, and maximum **2 missed payments** (worst status `2`) in the **last 24 months**.
- **New Unsecured Loan Applications (`CRED_NEW_UNSECURED_FLAG`):** If the applicant has recently applied for or taken out a new unsecured loan, raise an Amber Referral to verify that the funds are not being used to fund the BTL deposit and that total debt-service commitments remain sustainable.

## RULE_CRED_04: Defaults & Communication Defaults Exclusion
- **Last 12 Months:** **0 defaults** permitted (any non-communication default in the last 12 months is a **Hard Decline / OUT_OF_APPETITE**).
- **13 to 36 Months:** Maximum **1 default** permitted, provided it is **up to £500** and **fully settled** prior to application (`CRED_SETTLED_DEFAULT_CHECK`). Unsettled defaults or defaults over £500 in months 13–36 are **Hard Decline (OUT_OF_APPETITE)**.
- **Communication Defaults Ignored:** All telecom, mobile phone, broadband, and utility communication defaults are **ignored** and do not count toward adverse credit limits.

## RULE_CRED_05: Payday Loans & Debt Management Plans (DMPs)
- **Payday Loans:** **0 payday loans** permitted in the **last 6 months** (**Hard Decline / OUT_OF_APPETITE** if any payday loan appears within 6 months).
- **Debt Management Plans (DMPs):** Considered only when **satisfactorily maintained for at least the last 12 months** (`CRED_DMP_12M_VERIFY`).

## RULE_CRED_06: Bankruptcy, IVA, DRO & Repossessions
- **Bankruptcy / Sequestration:** **0** permitted in the **last 6 years** (**Hard Decline / OUT_OF_APPETITE**).
- **IVA / CVA / Trust Deed / Debt Relief Order (DRO):** **0** permitted in the **last 36 months** (**Hard Decline / OUT_OF_APPETITE**).
- **Repossessions:** Both **forced and voluntary repossessions** are strictly unacceptable at any time (**Hard Decline / OUT_OF_APPETITE**).