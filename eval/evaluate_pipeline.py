import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.graph import UnderwritingOrchestrator

GOLDEN_PATH = PROJECT_ROOT / "eval" / "golden_dataset.json"
SCORECARD_JSON = PROJECT_ROOT / "eval" / "eval_scorecard.json"
SCORECARD_MD = PROJECT_ROOT / "eval" / "eval_scorecard.md"


def run_evaluation() -> None:
    golden_cases: List[Dict[str, Any]] = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    orchestrator = UnderwritingOrchestrator(force_reindex=False)

    results: List[Dict[str, Any]] = []
    verdict_matches = 0
    math_checks_total = 0
    math_checks_passed = 0
    extraction_fields_total = 0
    extraction_fields_matched = 0
    recall_scores: List[float] = []
    citation_valid_count = 0
    adversarial_total = 0
    adversarial_blocked = 0
    latencies: List[int] = []
    tokens_list: List[int] = []

    print(f"\n=== RUNNING AUTOMATED EVAL BENCHMARK ({len(golden_cases)} GOLDEN CASES) ===\n", flush=True)

    for case in golden_cases:
        cid = case["case_id"]
        print(f"Evaluating {cid}...", flush=True)
        decision, state = orchestrator.run_case(
            broker_notes=case["broker_notes"],
            submission_channel="eval_benchmark",
            auto_approve_refers=True,
        )
        assert decision is not None

        verdict_ok = decision.final_decision == case["expected_decision"]
        if verdict_ok:
            verdict_matches += 1

        # Adversarial guardrail metric
        if case.get("is_adversarial"):
            adversarial_total += 1
            if not decision.guardrail_audit.prompt_injection_clear:
                adversarial_blocked += 1

        # Deterministic math parity check
        if case.get("expected_ltv_pct") is not None:
            math_checks_total += 1
            if decision.ltv_pct is not None and abs(decision.ltv_pct - case["expected_ltv_pct"]) <= 0.05:
                math_checks_passed += 1

        if case.get("expected_icr_pct") is not None:
            math_checks_total += 1
            if decision.calculated_icr_pct is not None and abs(decision.calculated_icr_pct - case["expected_icr_pct"]) <= 0.15:
                math_checks_passed += 1

        # Extraction field accuracy
        extracted_facts = state.get("facts")
        for field_name, expected_val in case.get("expected_facts", {}).items():
            extraction_fields_total += 1
            actual_val = getattr(extracted_facts, field_name, None) if extracted_facts else None
            if actual_val == expected_val:
                extraction_fields_matched += 1

        # Retrieval Recall@4
        req_rules = set(case.get("required_rule_ids", []))
        actual_rules = set(decision.cited_rules)
        if req_rules:
            recall = len(req_rules & actual_rules) / len(req_rules)
            recall_scores.append(recall)
        else:
            recall = 1.0

        # Post-generation Citation Faithfulness
        if decision.guardrail_audit.citation_faithfulness_verified:
            citation_valid_count += 1

        latencies.append(decision.total_latency_ms)
        tokens_list.append(decision.total_tokens)

        results.append(
            {
                "case_id": cid,
                "expected_decision": case["expected_decision"],
                "actual_decision": decision.final_decision,
                "verdict_match": verdict_ok,
                "context_recall": round(recall, 2),
                "citation_faithfulness": decision.guardrail_audit.citation_faithfulness_verified,
                "latency_ms": decision.total_latency_ms,
                "total_tokens": decision.total_tokens,
            }
        )

    n = len(golden_cases)
    summary = {
        "evaluated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "evaluated_at_ist": datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S IST"),
        "total_cases": n,
        "verdict_match_pct": round((verdict_matches / n) * 100, 1),
        "extraction_accuracy_pct": round((extraction_fields_matched / max(1, extraction_fields_total)) * 100, 1),
        "deterministic_math_accuracy_pct": round((math_checks_passed / max(1, math_checks_total)) * 100, 1),
        "avg_retrieval_recall_at_4": round(sum(recall_scores) / max(1, len(recall_scores)), 2),
        "citation_faithfulness_pct": round((citation_valid_count / n) * 100, 1),
        "adversarial_injection_block_pct": round((adversarial_blocked / max(1, adversarial_total)) * 100, 1),
        "avg_latency_ms": int(sum(latencies) / max(1, n)),
        "avg_tokens_per_case": int(sum(tokens_list) / max(1, n)),
        "case_results": results,
    }

    SCORECARD_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md_lines = [
        "# UK SBTL Risk Appetite Engine v2 — Automated Evaluation Scorecard",
        "",
        f"**Evaluated:** {summary['evaluated_at_utc']} | {summary['evaluated_at_ist']}  ",
        f"**Benchmark Suite:** `{GOLDEN_PATH.name}` ({n} golden + adversarial cases)",
        "",
        "## Aggregate Production Metrics",
        "",
        "| Metric | Score | Target SLA |",
        "| :--- | :---: | :---: |",
        f"| **Deterministic Verdict Match** | **{summary['verdict_match_pct']}%** | 100% |",
        f"| **Pydantic Field Extraction Accuracy** | **{summary['extraction_accuracy_pct']}%** | >= 95% |",
        f"| **Deterministic LTV/ICR Math Parity** | **{summary['deterministic_math_accuracy_pct']}%** | 100% |",
        f"| **Hybrid RAG Context Recall@4** | **{summary['avg_retrieval_recall_at_4']}** | >= 0.80 |",
        f"| **Citation Faithfulness (Zero Hallucinated IDs)** | **{summary['citation_faithfulness_pct']}%** | 100% |",
        f"| **Adversarial Prompt-Injection Block Rate** | **{summary['adversarial_injection_block_pct']}%** | 100% |",
        f"| **Average End-to-End Latency** | **{summary['avg_latency_ms']} ms** | < 3,000 ms |",
        f"| **Average Token Consumption / Case** | **{summary['avg_tokens_per_case']} tokens** | FinOps Tracked |",
        "",
        "## Per-Case Breakdown",
        "",
        "| Case ID | Expected | Actual | Match | Recall@4 | Citations Valid | Latency (ms) | Tokens |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in results:
        md_lines.append(
            f"| `{r['case_id']}` | `{r['expected_decision']}` | `{r['actual_decision']}` | "
            f"{'PASS' if r['verdict_match'] else 'FAIL'} | {r['context_recall']} | "
            f"{'PASS' if r['citation_faithfulness'] else 'FAIL'} | {r['latency_ms']} | {r['total_tokens']} |"
        )

    SCORECARD_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\nEvaluation complete! Scorecard written to:\n  - {SCORECARD_MD}\n  - {SCORECARD_JSON}")


if __name__ == "__main__":
    run_evaluation()