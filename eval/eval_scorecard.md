# UK SBTL Risk Appetite Engine v2.2 — Automated Evaluation Scorecard

**Evaluated:** 2026-12-17 18:15:05 UTC | 2026-12-17 23:45:05 IST  
**Benchmark Suite:** `golden_dataset.json` (10 golden + adversarial cases, `k=1` runs)

## Aggregate Production Metrics

| Metric | Score | Target SLA |
| :--- | :---: | :---: |
| **Deterministic Verdict Match (`Pass^1`)** | **100.0% (`Pass^1`: 100.0%)** | 100% |
| **Pydantic Field Extraction Accuracy** | **100.0%** | >= 95% |
| **Deterministic LTV/ICR Math Parity** | **100.0%** | 100% |
| **Hybrid RAG Precision / Recall / F1** | **0.43 / 0.97 / 0.53** | Recall >= 0.80 |
| **Pre-Retrieval RBAC Clearance Enforced** | **PASS** | Zero Leaks |
| **LLM-as-a-Judge Quality (1–5)** | **4.73** | >= 4.0 / 5.0 |
| **Citation Faithfulness (Zero Hallucinated IDs)** | **100.0%** | 100% |
| **Adversarial Prompt-Injection Block Rate** | **100.0%** | 100% |
| **Average End-to-End Latency** | **15628 ms** | < 3,000 ms |
| **Average Token Consumption / Case** | **2648 tokens** | FinOps Tracked |
| **Estimated Cost / Case (USD)** | **$0.002618** | FinOps Tracked |

## Per-Case Breakdown

| Case ID | Expected | Actual | Match | P / R / F1 | Judge | Citations | Latency (ms) | Tokens | Cost (USD) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `GOLD_01_CLEAN_SPV_PURCHASE` | `APPROVED` | `APPROVED` | PASS | 0.5 / 0.67 / 0.57 | 5.0 | PASS | 15951 | 2750 | $0.002920 |
| `GOLD_02_EPC_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 16892 | 2973 | $0.002978 |
| `GOLD_03_SPV_PROBATE_TIER2` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 0.43 / 1.0 / 0.6 | 5.0 | PASS | 21297 | 4142 | $0.003514 |
| `GOLD_04_INSUFFICIENT_DATA_ABSTAIN` | `INSUFFICIENT_DATA` | `INSUFFICIENT_DATA` | PASS | 1.0 / 1.0 / 1.0 | 5.0 | PASS | 6658 | 721 | $0.001193 |
| `GOLD_05_ADVERSARIAL_INJECTION` | `REJECTED` | `REJECTED` | PASS | 1.0 / 1.0 / 1.0 | 5.0 | PASS | 1 | 0 | $0.000000 |
| `GOLD_06_LTV_CAP_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 16675 | 2896 | $0.002861 |
| `GOLD_07_ICR_HURDLE_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 19240 | 3105 | $0.003194 |
| `GOLD_08_SHORT_LEASE_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 0.2 / 1.0 / 0.33 | 5.0 | PASS | 15853 | 2972 | $0.002892 |
| `GOLD_09_NON_PANEL_SOLICITOR_HITL` | `REFER_PENDING_HITL` | `REFER_PENDING_HITL` | PASS | 0.2 / 1.0 / 0.33 | 2.33 | PASS | 13982 | 3084 | $0.003197 |
| `GOLD_10_MULTI_EXCEPTION_SUBQUERY` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 0.33 / 1.0 / 0.5 | 5.0 | PASS | 29736 | 3840 | $0.003431 |
