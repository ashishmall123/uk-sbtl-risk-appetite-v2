# Policy 06: Deposit Sources, Builder Incentives & Inherited Property (Probate)

## RULE_DEP_01: Applicant's Own Funds & Equity Release
- **Personal Savings:** Acceptable with standard source-of-funds verification (bank statements).
- **Equity Raised from Another Property:** Acceptable as a purchase deposit, provided a copy of the **European Standardised Information Sheet (ESIS)** or mortgage offer for the capital-raising property is supplied.

## RULE_DEP_02: Gifted Deposits & Acceptable Family Donors
- Full or partial deposits via a **non-repayable gift** are acceptable only from immediate or close family relatives:
  - **Permitted Donors:** Spouse/civil partner, parent, child, grandparent, brother, sister, uncle/aunt, foster parent, legal guardian, and step-relatives.
- **Mandatory Gift Verification (`DEP_GIFT_VERIFY`):** Whenever a gifted deposit is present, the submission must record the **donor's full name, gift amount, family relationship, and transfer status** (already transferred vs. yet to be transferred prior to completion) along with a signed gifted deposit declaration.
- **Hard Decline (OUT_OF_APPETITE):** Gifted deposits from non-relatives, friends, business associates, or repayable third-party loans.

## RULE_DEP_03: Gifted Equity Prohibition
- **Hard Decline (OUT_OF_APPETITE):** **Gifted equity is not acceptable** under any circumstances (e.g., purchasing a property at an undervalue from a family member using the equity discount as the deposit).

## RULE_DEP_04: House Builder Incentives & Part Exchange
- **Financial / Monetary Incentives (5% Cap):** Monetary sales incentives—including **builder gifted deposits**, payment of legal costs, or Stamp Duty (SDLT) contributions—are acceptable only if the **combined total value does not exceed 5% of the purchase price** (`DEP_BUILDER_INCENTIVE_CHECK`). Incentives exceeding 5% require LTV reduction or referral.
- **Builder Part Exchange:** Equity derived from the sale of an existing property to a house builder under a formal part-exchange scheme is acceptable.
- **Non-Monetary Incentives:** White goods, electrical appliances, flooring, curtains/blinds, and kitchen/bathroom upgrades are acceptable and excluded from the 5% financial cap.

## RULE_DEP_05: Director's Loans & Intercompany Loans
- **Corporate Deposit Sources:** **Director's loans** and **intercompany loans** from a UK-registered parent or group company are acceptable deposit sources for Limited Company / SPV purchases (`DEP_CORP_LOAN_CHECK`).
- **Verification Condition:** Confirm source of funds into the lending director/parent company and verify that any intercompany loan is subordinated or free from third-party charges over the security property.

## RULE_DEP_06: Inherited Property & Grant of Probate
- **Grant of Probate Mandate (`DEP_PROBATE_REQUIRED`):** Where the security property has been inherited following the death of the previous owner—particularly on early/Day-1 remortgage applications owned for less than 6 months—a formal **Grant of Probate** (or Letters of Administration) and executor assent/title transfer evidence are mandatory prior to offer/completion.