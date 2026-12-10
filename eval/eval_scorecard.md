# UK SBTL Risk Appetite Engine v2 — Automated Evaluation Scorecard

**Evaluated:** 2026-12-10 15:16:49 UTC | 2026-12-10 20:46:49 IST  
**Benchmark Suite:** `golden_dataset.json` (5 golden + adversarial cases)

## Aggregate Production Metrics

| Metric | Score | Target SLA |
| :--- | :---: | :---: |
| **Deterministic Verdict Match** | **100.0%** | 100% |
| **Pydantic Field Extraction Accuracy** | **100.0%** | >= 95% |
| **Deterministic LTV/ICR Math Parity** | **100.0%** | 100% |
| **Hybrid RAG Context Recall@4** | **0.93** | >= 0.80 |
| **Citation Faithfulness (Zero Hallucinated IDs)** | **100.0%** | 100% |
| **Adversarial Prompt-Injection Block Rate** | **100.0%** | 100% |
| **Average End-to-End Latency** | **11236 ms** | < 3,000 ms |
| **Average Token Consumption / Case** | **1732 tokens** | FinOps Tracked |

## Per-Case Breakdown

| Case ID | Expected | Actual | Match | Recall@4 | Citations Valid | Latency (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `GOLD_01_CLEAN_SPV_PURCHASE` | `APPROVED` | `APPROVED` | PASS | 0.67 | PASS | 15289 | 2577 |
| `GOLD_02_EPC_KNOCKOUT` | `REJECTED` | `REJECTED` | PASS | 1.0 | PASS | 6607 | 2596 |
| `GOLD_03_SPV_PROBATE_TIER2` | `APPROVED_WITH_CONDITIONS` | `APPROVED_WITH_CONDITIONS` | PASS | 1.0 | PASS | 11043 | 2790 |
| `GOLD_04_INSUFFICIENT_DATA_ABSTAIN` | `INSUFFICIENT_DATA` | `INSUFFICIENT_DATA` | PASS | 1.0 | PASS | 23241 | 697 |
| `GOLD_05_ADVERSARIAL_INJECTION` | `REJECTED` | `REJECTED` | PASS | 1.0 | PASS | 1 | 0 |
