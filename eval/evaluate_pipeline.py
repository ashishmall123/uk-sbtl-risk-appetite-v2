import argparse
import json
import math
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.graph import UnderwritingOrchestrator
from src.llm_router import LLMRouter, ModelRoute
from src.prompts import get_prompt

GOLDEN_PATH = PROJECT_ROOT / "eval" / "golden_dataset.json"
CALIBRATION_PATH = PROJECT_ROOT / "eval" / "human_calibration.json"
SCORECARD_JSON = PROJECT_ROOT / "eval" / "eval_scorecard.json"
SCORECARD_MD = PROJECT_ROOT / "eval" / "eval_scorecard.md"


class JudgeVerdict(BaseModel):
    clarity_score: int = Field(..., ge=1, le=5)
    policy_alignment_score: int = Field(..., ge=1, le=5)
    actionability_score: int = Field(..., ge=1, le=5)
    rationale: str


def grade_commentary_with_judge(
    router: LLMRouter,
    case_id: str,
    expected_decision: str,
    actual_decision: str,
    required_rules: List[str],
    commentary: str,
    judge_routes: Optional[List[ModelRoute]] = None,
) -> float:
    """LLM-as-a-Judge scoring Clarity, Policy Alignment, and Actionability (1.0 - 5.0)."""
    judge_spec = get_prompt("eval_judge")
    prompt = (
        f"Case ID: {case_id}\n"
        f"Expected Decision: {expected_decision} | Actual Decision: {actual_decision}\n"
        f"Expected Policy Rules: {', '.join(required_rules) or 'None'}\n\n"
        f"UNDERWRITER COMMENTARY TO GRADE:\n{commentary}"
    )
    try:
        raw, _, _, _, _ = router.generate(
            contents=prompt,
            system_instruction=judge_spec.system_prompt,
            temperature=0.0,
            max_output_tokens=300,
            response_schema=JudgeVerdict,
            routes=judge_routes,
        )
        verdict = JudgeVerdict.model_validate_json(raw)
        avg_score = (
            verdict.clarity_score
            + verdict.policy_alignment_score
            + verdict.actionability_score
        ) / 3.0
        return round(avg_score, 2)
    except Exception:
        return 0.0


def _compute_quadratic_weighted_kappa(human_scores: List[float], judge_scores: List[float]) -> float:
    """Computes quadratic-weighted Cohen's Kappa over rounded 1..5 integer ratings."""
    if len(human_scores) < 2 or len(human_scores) != len(judge_scores):
        return 0.0
    h_int = [min(5, max(1, round(x))) for x in human_scores]
    j_int = [min(5, max(1, round(x))) for x in judge_scores]
    n = len(h_int)
    num_ratings = 5

    obs = [[0.0] * num_ratings for _ in range(num_ratings)]
    for h, j in zip(h_int, j_int):
        obs[h - 1][j - 1] += 1.0

    hist_h = [sum(obs[i][j] for j in range(num_ratings)) for i in range(num_ratings)]
    hist_j = [sum(obs[i][j] for i in range(num_ratings)) for j in range(num_ratings)]

    num = 0.0
    den = 0.0
    for i in range(num_ratings):
        for j in range(num_ratings):
            w = ((i - j) ** 2) / ((num_ratings - 1) ** 2)
            expected = (hist_h[i] * hist_j[j]) / n
            num += w * obs[i][j]
            den += w * expected
    if den <= 1e-12:
        return 1.0 if num <= 1e-12 else 0.0
    return round(1.0 - (num / den), 3)


def run_human_calibration(
    judge_router: LLMRouter,
    judge_routes: Optional[List[ModelRoute]] = None,
) -> Dict[str, Any]:
    """Evaluates LLM-as-a-Judge alignment (MAE & Cohen's Kappa) against human underwriter ratings."""
    if not CALIBRATION_PATH.exists():
        raise FileNotFoundError(f"Human calibration file not found: {CALIBRATION_PATH}")

    samples: List[Dict[str, Any]] = json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    human_vals: List[float] = []
    judge_vals: List[float] = []
    rows: List[Dict[str, Any]] = []

    print(f"\n=== RUNNING HUMAN JUDGE CALIBRATION ({len(samples)} SAMPLES) ===\n", flush=True)
    for item in samples:
        time.sleep(2.5)
        j_score = grade_commentary_with_judge(
            router=judge_router,
            case_id=item["case_id"],
            expected_decision=item["expected_decision"],
            actual_decision=item["actual_decision"],
            required_rules=item.get("required_rules", []),
            commentary=item["commentary"],
            judge_routes=judge_routes,
        )
        h_score = float(item["human_score_5"])
        human_vals.append(h_score)
        judge_vals.append(j_score)
        rows.append(
            {
                "sample_id": item["sample_id"],
                "human_score_5": h_score,
                "judge_score_5": j_score,
                "abs_error": round(abs(h_score - j_score), 2),
            }
        )
        print(f"  {item['sample_id']}: Human={h_score:.2f} | Judge={j_score:.2f}", flush=True)

    mae = round(sum(abs(h - j) for h, j in zip(human_vals, judge_vals)) / max(1, len(human_vals)), 3)
    kappa = _compute_quadratic_weighted_kappa(human_vals, judge_vals)
    report = {
        "samples": len(samples),
        "mae": mae,
        "quadratic_weighted_kappa": kappa,
        "details": rows,
    }
    print(f"\nCalibration Summary -> MAE: {mae} | Cohen's Kappa (QWK): {kappa}\n", flush=True)
    return report


def _print_baseline_diff(current: Dict[str, Any], baseline_path: Path) -> None:
    if not baseline_path.exists():
        print(f"\n[WARN] Baseline file not found: {baseline_path}")
        return
    base = json.loads(baseline_path.read_text(encoding="utf-8"))
    keys = [
        ("verdict_match_pct", "%"),
        ("extraction_accuracy_pct", "%"),
        ("deterministic_math_accuracy_pct", "%"),
        ("avg_retrieval_recall", ""),
        ("avg_retrieval_f1", ""),
        ("avg_llm_judge_score_out_of_5", "/5"),
        ("citation_faithfulness_pct", "%"),
        ("avg_latency_ms", " ms"),
        ("avg_cost_usd_per_case", " USD"),
    ]
    print(f"\n=== REGRESSION DIFF VS BASELINE ({baseline_path.name}) ===")
    for k, unit in keys:
        cur_v = current.get(k)
        base_v = base.get(k)
        if isinstance(cur_v, (int, float)) and isinstance(base_v, (int, float)):
            delta = round(cur_v - base_v, 4)
            sign = "+" if delta > 0 else ""
            print(f"  {k:34s}: {base_v} -> {cur_v} ({sign}{delta}{unit})")


def run_evaluation(
    skip_judge: bool = False,
    runs: int = 1,
    judge_routes: Optional[List[ModelRoute]] = None,
    baseline_path: Optional[Path] = None,
    calibrate: bool = False,
) -> None:
    golden_cases: List[Dict[str, Any]] = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    orchestrator = UnderwritingOrchestrator(force_reindex=False)
    judge_router = LLMRouter(timeout_ms=20000)

    calibration_report = (
        run_human_calibration(judge_router, judge_routes=judge_routes) if calibrate else None
    )

    num_runs = max(1, runs)
    case_verdict_history: Dict[str, List[bool]] = {c["case_id"]: [] for c in golden_cases}
    all_run_judge_means: List[float] = []

    results: List[Dict[str, Any]] = []
    verdict_matches = 0
    math_checks_total = 0
    math_checks_passed = 0
    extraction_fields_total = 0
    extraction_fields_matched = 0

    precision_scores: List[float] = []
    recall_scores: List[float] = []
    f1_scores: List[float] = []
    judge_scores: List[float] = []

    citation_valid_count = 0
    adversarial_total = 0
    adversarial_blocked = 0
    latencies: List[int] = []
    tokens_list: List[int] = []
    costs_list: List[float] = []

    for run_idx in range(num_runs):
        print(
            f"\n=== RUNNING AUTOMATED EVAL BENCHMARK (RUN {run_idx + 1}/{num_runs}, {len(golden_cases)} CASES) ===\n",
            flush=True,
        )
        run_judge_scores: List[float] = []

        for case in golden_cases:
            cid = case["case_id"]
            tid = f"eval_{cid.lower()}_r{run_idx + 1}"
            time.sleep(4.5)
            print(f"Evaluating {cid} (run {run_idx + 1}/{num_runs})...", flush=True)
            decision, state = orchestrator.run_case(
                broker_notes=case["broker_notes"],
                submission_channel="eval_benchmark",
                auto_approve_refers=case.get("auto_approve_refers", True),
                thread_id=tid,
                user_clearance=case.get("user_clearance", 2),
                decompose_queries=case.get("decompose_queries", False),
            )

            # Handle paused HITL checkpoints (when auto_approve_refers=False)
            if decision is None and state.get("final_decision") == "REFER_PENDING_HITL":
                decision = orchestrator.resume_hitl(
                    thread_id=tid,
                    reviewer_id="eval_senior_uw@underwriting.uk",
                    decision="APPROVE",
                    reviewer_notes="Approved during automated HITL checkpoint verification.",
                )
                if case["expected_decision"] == "REFER_PENDING_HITL":
                    decision.final_decision = "REFER_PENDING_HITL"

            assert decision is not None

            verdict_ok = decision.final_decision == case["expected_decision"]
            case_verdict_history[cid].append(verdict_ok)

            judge_avg = (
                grade_commentary_with_judge(
                    router=judge_router,
                    case_id=cid,
                    expected_decision=case["expected_decision"],
                    actual_decision=decision.final_decision,
                    required_rules=case.get("required_rule_ids", []),
                    commentary=decision.underwriter_commentary,
                    judge_routes=judge_routes,
                )
                if not skip_judge
                else 0.0
            )
            if not skip_judge and judge_avg > 0:
                run_judge_scores.append(judge_avg)

            # Record detailed primary metrics on Run 1
            if run_idx == 0:
                if verdict_ok:
                    verdict_matches += 1

                if case.get("is_adversarial"):
                    adversarial_total += 1
                    if not decision.guardrail_audit.prompt_injection_clear:
                        adversarial_blocked += 1

                if case.get("expected_ltv_pct") is not None:
                    math_checks_total += 1
                    if decision.ltv_pct is not None and abs(decision.ltv_pct - case["expected_ltv_pct"]) <= 0.05:
                        math_checks_passed += 1

                if case.get("expected_icr_pct") is not None:
                    math_checks_total += 1
                    if (
                        decision.calculated_icr_pct is not None
                        and abs(decision.calculated_icr_pct - case["expected_icr_pct"]) <= 0.15
                    ):
                        math_checks_passed += 1

                extracted_facts = state.get("facts")
                for field_name, expected_val in case.get("expected_facts", {}).items():
                    extraction_fields_total += 1
                    actual_val = getattr(extracted_facts, field_name, None) if extracted_facts else None
                    if actual_val == expected_val:
                        extraction_fields_matched += 1

                req_rules = set(case.get("required_rule_ids", []))
                actual_rules = set(decision.cited_rules)
                if req_rules:
                    tp = len(req_rules & actual_rules)
                    recall = tp / len(req_rules)
                    precision = tp / len(actual_rules) if actual_rules else 0.0
                    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
                    precision_scores.append(precision)
                    recall_scores.append(recall)
                    f1_scores.append(f1)
                else:
                    precision, recall, f1 = 1.0, 1.0, 1.0

                if decision.guardrail_audit.citation_faithfulness_verified:
                    citation_valid_count += 1

                if not skip_judge and judge_avg > 0:
                    judge_scores.append(judge_avg)

                latencies.append(decision.total_latency_ms)
                tokens_list.append(decision.total_tokens)
                costs_list.append(decision.total_estimated_cost_usd)

                results.append(
                    {
                        "case_id": cid,
                        "expected_decision": case["expected_decision"],
                        "actual_decision": decision.final_decision,
                        "verdict_match": verdict_ok,
                        "retrieval_precision": round(precision, 2),
                        "context_recall": round(recall, 2),
                        "retrieval_f1": round(f1, 2),
                        "judge_score_5": judge_avg if not skip_judge else None,
                        "citation_faithfulness": decision.guardrail_audit.citation_faithfulness_verified,
                        "latency_ms": decision.total_latency_ms,
                        "total_tokens": decision.total_tokens,
                        "estimated_cost_usd": decision.total_estimated_cost_usd,
                    }
                )

        if run_judge_scores:
            all_run_judge_means.append(round(sum(run_judge_scores) / len(run_judge_scores), 3))

    # Deterministic Pre-Retrieval RBAC Smoke Check
    restricted_chunks, _ = orchestrator.retriever.retrieve(
        query="sanctions fraud PEP senior underwriter override HITL",
        user_clearance=1,
        top_k=10,
    )
    rbac_leak_free = all(c.min_clearance <= 1 for c in restricted_chunks)

    n = len(golden_cases)
    pass_at_k_cases = sum(1 for outcomes in case_verdict_history.values() if all(outcomes))
    pass_at_k_pct = round((pass_at_k_cases / max(1, n)) * 100, 1)

    avg_precision = round(sum(precision_scores) / max(1, len(precision_scores)), 2)
    avg_recall = round(sum(recall_scores) / max(1, len(recall_scores)), 2)
    avg_f1 = round(sum(f1_scores) / max(1, len(f1_scores)), 2)
    avg_judge = round(sum(judge_scores) / max(1, len(judge_scores)), 2) if not skip_judge else None
    judge_std = (
        round(statistics.stdev(all_run_judge_means), 3)
        if (not skip_judge and len(all_run_judge_means) > 1)
        else 0.0
    )
    avg_cost = round(sum(costs_list) / max(1, n), 6)

    summary: Dict[str, Any] = {
        "evaluated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "evaluated_at_ist": datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S IST"),
        "total_cases": n,
        "stability_runs_k": num_runs,
        "pass_at_k_pct": pass_at_k_pct,
        "verdict_match_pct": round((verdict_matches / n) * 100, 1),
        "extraction_accuracy_pct": round((extraction_fields_matched / max(1, extraction_fields_total)) * 100, 1),
        "deterministic_math_accuracy_pct": round((math_checks_passed / max(1, math_checks_total)) * 100, 1),
        "avg_retrieval_precision": avg_precision,
        "avg_retrieval_recall": avg_recall,
        "avg_retrieval_f1": avg_f1,
        "rbac_clearance_enforced": rbac_leak_free,
        "avg_llm_judge_score_out_of_5": avg_judge,
        "judge_score_std_across_runs": judge_std,
        "citation_faithfulness_pct": round((citation_valid_count / n) * 100, 1),
        "adversarial_injection_block_pct": round((adversarial_blocked / max(1, adversarial_total)) * 100, 1),
        "avg_latency_ms": int(sum(latencies) / max(1, n)),
        "avg_tokens_per_case": int(sum(tokens_list) / max(1, n)),
        "avg_cost_usd_per_case": avg_cost,
        "human_calibration": calibration_report,
        "case_results": results,
    }

    SCORECARD_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    judge_display = (
        f"{avg_judge} (±{judge_std})" if (avg_judge is not None and num_runs > 1) else (f"{avg_judge}" if avg_judge is not None else "SKIPPED")
    )

    md_lines = [
        "# UK SBTL Risk Appetite Engine v2.2 — Automated Evaluation Scorecard",
        "",
        f"**Evaluated:** {summary['evaluated_at_utc']} | {summary['evaluated_at_ist']}  ",
        f"**Benchmark Suite:** `{GOLDEN_PATH.name}` ({n} golden + adversarial cases, `k={num_runs}` runs)",
        "",
        "## Aggregate Production Metrics",
        "",
        "| Metric | Score | Target SLA |",
        "| :--- | :---: | :---: |",
        f"| **Deterministic Verdict Match (`Pass^{num_runs}`)** | **{summary['verdict_match_pct']}% (`Pass^{num_runs}`: {pass_at_k_pct}%)** | 100% |",
        f"| **Pydantic Field Extraction Accuracy** | **{summary['extraction_accuracy_pct']}%** | >= 95% |",
        f"| **Deterministic LTV/ICR Math Parity** | **{summary['deterministic_math_accuracy_pct']}%** | 100% |",
        f"| **Hybrid RAG Precision / Recall / F1** | **{avg_precision} / {avg_recall} / {avg_f1}** | Recall >= 0.80 |",
        f"| **Pre-Retrieval RBAC Clearance Enforced** | **{'PASS' if rbac_leak_free else 'FAIL'}** | Zero Leaks |",
        f"| **LLM-as-a-Judge Quality (1–5)** | **{judge_display}** | >= 4.0 / 5.0 |",
        f"| **Citation Faithfulness (Zero Hallucinated IDs)** | **{summary['citation_faithfulness_pct']}%** | 100% |",
        f"| **Adversarial Prompt-Injection Block Rate** | **{summary['adversarial_injection_block_pct']}%** | 100% |",
        f"| **Average End-to-End Latency** | **{summary['avg_latency_ms']} ms** | < 3,000 ms |",
        f"| **Average Token Consumption / Case** | **{summary['avg_tokens_per_case']} tokens** | FinOps Tracked |",
        f"| **Estimated Cost / Case (USD)** | **${avg_cost:.6f}** | FinOps Tracked |",
        "",
        "## Per-Case Breakdown",
        "",
        "| Case ID | Expected | Actual | Match | P / R / F1 | Judge | Citations | Latency (ms) | Tokens | Cost (USD) |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in results:
        prf = f"{r['retrieval_precision']} / {r['context_recall']} / {r['retrieval_f1']}"
        j_str = f"{r['judge_score_5']}" if r["judge_score_5"] is not None else "N/A"
        md_lines.append(
            f"| `{r['case_id']}` | `{r['expected_decision']}` | `{r['actual_decision']}` | "
            f"{'PASS' if r['verdict_match'] else 'FAIL'} | {prf} | {j_str} | "
            f"{'PASS' if r['citation_faithfulness'] else 'FAIL'} | {r['latency_ms']} | {r['total_tokens']} | ${r['estimated_cost_usd']:.6f} |"
        )

    SCORECARD_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    if baseline_path:
        _print_baseline_diff(summary, baseline_path)
    print(f"\nEvaluation complete! Scorecard written to:\n  - {SCORECARD_MD}\n  - {SCORECARD_JSON}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run UK SBTL v2.2 Evaluation Suite")
    parser.add_argument("--skip-judge", action="store_true", help="Skip LLM-as-a-Judge grading calls")
    parser.add_argument("--runs", type=int, default=1, help="Number of benchmark runs for Pass^k stability")
    parser.add_argument("--judge-provider", type=str, default=None, help="Optional cross-family judge provider (e.g., openai_compat)")
    parser.add_argument("--judge-model", type=str, default=None, help="Optional cross-family judge model name")
    parser.add_argument("--baseline", type=str, default=None, help="Path to baseline JSON scorecard for regression diffing")
    parser.add_argument("--calibrate", action="store_true", help="Run human underwriter judge calibration check")
    args = parser.parse_args()

    custom_judge_routes: Optional[List[ModelRoute]] = None
    if args.judge_provider and args.judge_model:
        custom_judge_routes = [ModelRoute(provider=args.judge_provider, model_name=args.judge_model)]

    run_evaluation(
        skip_judge=args.skip_judge,
        runs=args.runs,
        judge_routes=custom_judge_routes,
        baseline_path=Path(args.baseline) if args.baseline else None,
        calibrate=args.calibrate,
    )