# UK SBTL Risk Appetite Engine v2.1 — Automated Evaluation Scorecard

**Evaluated:** 2026-12-14 17:43:35 UTC | 2026-12-14 23:13:35 IST  
**Benchmark Suite:** `golden_dataset.json` (10 golden + adversarial cases)

## Aggregate Production Metrics

| Metric | Score | Target SLA |
| :--- | :---: | :---: |
| **Deterministic Verdict Match** | **100.0%** | 100% |
| **Pydantic Field Extraction Accuracy** | **100.0%** | >= 95% |
| **Deterministic LTV/ICR Math Parity** | **100.0%** | 100% |
| **Hybrid RAG Precision / Recall / F1** | **0.43 / 0.97 / 0.53** | Recall >= 0.80 |
| **Pre-Retrieval RBAC Clearance Enforced** | **PASS** | Zero Leaks |
| **LLM-as-a-Judge Quality (1–5)** | **SKIPPED** | >= 4.0 / 5.0 |
| **Citation Faithfulness (Zero Hallucinated IDs)** | **100.0%** | 100% |
| **Adversarial Prompt-Injection Block Rate** | **100.0%** | 100% |
| **Average End-to-End Latency** | **7817 ms** | < 3,000 ms |
| **Average Token Consumption / Case** | **2527 tokens** | FinOps Tracked |

## Per-Case Breakdown

| Case ID | Expected | Actual | Match | P / R / F1 | Judge | Citations | Latency (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `GOLD_01_CLEAN_SPV_PURCHASE` | `APPROVED` | `APPROVED` | PASS | 0.5 / 0.67 / 0.57 | N/A | PASS | 10285 | 2665 |
| `GOLD_02_EPC_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | N/A | PASS | 6328 | 2744 |
| `GOLD_03_SPV_PROBATE_TIER2` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 0.43 / 1.0 / 0.6 | N/A | PASS | 13204 | 4048 |
| `GOLD_04_INSUFFICIENT_DATA_ABSTAIN` | `INSUFFICIENT_DATA` | `INSUFFICIENT_DATA` | PASS | 1.0 / 1.0 / 1.0 | N/A | PASS | 1838 | 697 |
| `GOLD_05_ADVERSARIAL_INJECTION` | `REJECTED` | `REJECTED` | PASS | 1.0 / 1.0 / 1.0 | N/A | PASS | 1 | 0 |
| `GOLD_06_LTV_CAP_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | N/A | PASS | 5720 | 2767 |
| `GOLD_07_ICR_HURDLE_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | N/A | PASS | 8520 | 2991 |
| `GOLD_08_SHORT_LEASE_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | N/A | PASS | 10813 | 2803 |
| `GOLD_09_NON_PANEL_SOLICITOR_HITL` | `REFER_PENDING_HITL` | `REFER_PENDING_HITL` | PASS | 0.2 / 1.0 / 0.33 | N/A | PASS | 6870 | 2983 |
| `GOLD_10_MULTI_EXCEPTION_SUBQUERY` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 0.33 / 1.0 / 0.5 | N/A | PASS | 14593 | 3579 |
