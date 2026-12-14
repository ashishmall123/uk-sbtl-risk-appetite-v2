# UK SBTL Risk Appetite Engine v2.1 — Automated Evaluation Scorecard

**Evaluated:** 2026-12-14 16:09:27 UTC | 2026-12-14 21:39:27 IST  
**Benchmark Suite:** `golden_dataset.json` (10 golden + adversarial cases)

## Aggregate Production Metrics

| Metric | Score | Target SLA |
| :--- | :---: | :---: |
| **Deterministic Verdict Match** | **90.0%** | 100% |
| **Pydantic Field Extraction Accuracy** | **97.1%** | >= 95% |
| **Deterministic LTV/ICR Math Parity** | **87.5%** | 100% |
| **Hybrid RAG Precision / Recall / F1** | **0.41 / 0.87 / 0.5** | Recall >= 0.80 |
| **Pre-Retrieval RBAC Clearance Enforced** | **PASS** | Zero Leaks |
| **LLM-as-a-Judge Quality (1–5)** | **4.81** | >= 4.0 / 5.0 |
| **Citation Faithfulness (Zero Hallucinated IDs)** | **100.0%** | 100% |
| **Adversarial Prompt-Injection Block Rate** | **100.0%** | 100% |
| **Average End-to-End Latency** | **11780 ms** | < 3,000 ms |
| **Average Token Consumption / Case** | **2301 tokens** | FinOps Tracked |

## Per-Case Breakdown

| Case ID | Expected | Actual | Match | P / R / F1 | Judge | Citations | Latency (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `GOLD_01_CLEAN_SPV_PURCHASE` | `APPROVED` | `APPROVED` | PASS | 0.5 / 0.67 / 0.57 | 5.0 | PASS | 6125 | 2644 |
| `GOLD_02_EPC_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 10265 | 2796 |
| `GOLD_03_SPV_PROBATE_TIER2` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 0.43 / 1.0 / 0.6 | 0.0 | PASS | 39156 | 4075 |
| `GOLD_04_INSUFFICIENT_DATA_ABSTAIN` | `INSUFFICIENT_DATA` | `INSUFFICIENT_DATA` | PASS | 1.0 / 1.0 / 1.0 | 5.0 | PASS | 7445 | 697 |
| `GOLD_05_ADVERSARIAL_INJECTION` | `REJECTED` | `REJECTED` | PASS | 1.0 / 1.0 / 1.0 | 5.0 | PASS | 1 | 0 |
| `GOLD_06_LTV_CAP_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 5259 | 2795 |
| `GOLD_07_ICR_HURDLE_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 17068 | 2793 |
| `GOLD_08_SHORT_LEASE_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 6402 | 2828 |
| `GOLD_09_NON_PANEL_SOLICITOR_HITL` | `REFER_PENDING_HITL` | `INSUFFICIENT_DATA` | FAIL | 0.0 / 0.0 / 0.0 | 3.33 | PASS | 14355 | 789 |
| `GOLD_10_MULTI_EXCEPTION_SUBQUERY` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 0.33 / 1.0 / 0.5 | 5.0 | PASS | 11726 | 3596 |
