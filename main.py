import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import List
from zoneinfo import ZoneInfo

from src.doc_parser import BrokerDocumentParser
from src.graph import UnderwritingOrchestrator
from src.schemas import UnderwritingDecision

PROJECT_ROOT = Path(__file__).resolve().parent
CASES_DIR = PROJECT_ROOT / "sample_cases"
OUTPUT_DIR = PROJECT_ROOT / "output"
AUDIT_CSV_PATH = OUTPUT_DIR / "underwriting_audit_log.csv"
REPORT_TXT_PATH = OUTPUT_DIR / "underwriting_report.txt"
SUPPORTED_CASE_EXTS = {".txt", ".pdf", ".png", ".jpg", ".jpeg"}


def format_decision_report(d: UnderwritingDecision) -> str:
    """Formats a single UnderwritingDecision into the 8-section executive credit memo."""
    ltv_str = f"{d.ltv_pct:.2f}%" if d.ltv_pct is not None else "N/A"
    stress_str = f"{d.stressed_rate_pct:.2f}%" if d.stressed_rate_pct is not None else "N/A"
    icr_str = (
        f"{d.calculated_icr_pct:.2f}% (Hurdle: {d.required_icr_pct:.0f}%)"
        if d.calculated_icr_pct is not None
        else "N/A"
    )
    ci_str = f"{d.ci_coverage_ratio:.2f}%" if d.ci_coverage_ratio is not None else "N/A (Interest-Only)"

    rules_str = (
        " | ".join(f"[{r['rule_id']}: {r['rerank_score']:.2f}]" for r in d.retrieved_rules)
        if d.retrieved_rules
        else "None"
    )

    lines = [
        "=" * 100,
        f"CASE REF         : {d.case_reference} | THREAD: {d.thread_id} | POLICY: {d.policy_version} | CHANNEL: {d.submission_channel}",
        f"APPLICANT        : {d.applicant_name}",
        f"FINAL DECISION   : {d.final_decision}",
        f"METRICS          : LTV: {ltv_str} | Stressed Rate: {stress_str} | ICR: {icr_str} | C&I Cov: {ci_str}",
        f"RETRIEVED RULES  : {rules_str}",
        "-" * 100,
        "SECURITY, PRIVACY & RESPONSIBLE AI GUARDRAIL AUDIT:",
        f"  * Prompt-Injection Scan  : {'CLEAR' if d.guardrail_audit.prompt_injection_clear else 'BLOCKED (' + str(d.guardrail_audit.blocked_reason) + ')'}",
        f"  * PII Redaction & Vault  : {d.guardrail_audit.pii_entities_masked} entity(ies) masked & re-hydrated locally ({', '.join(d.guardrail_audit.masked_entity_types) or 'None'})",
        f"  * Bias & Fairness Check  : {'PASSED' if d.guardrail_audit.bias_isolation_passed else 'FAILED'}",
        f"  * Citation Faithfulness  : {'VERIFIED' if d.guardrail_audit.citation_faithfulness_verified else 'STRIPPED UNVERIFIED: ' + ', '.join(d.guardrail_audit.unverified_citations_stripped)}",
        "-" * 100,
        "HUMAN-IN-THE-LOOP (HITL) CHECKPOINT AUDIT:",
        f"  * HITL Triggered?        : {'YES' if d.hitl_checkpoint.triggered else 'NO'} (Status: {d.hitl_checkpoint.status})",
    ]

    if d.hitl_checkpoint.triggered:
        lines.append(f"  * Trigger Reason(s)      : {', '.join(d.hitl_checkpoint.trigger_reasons)}")
        if d.hitl_checkpoint.reviewer_id:
            lines.append(
                f"  * Reviewer & Decision    : {d.hitl_checkpoint.reviewer_id} -> {d.hitl_checkpoint.status} "
                f"({d.hitl_checkpoint.reviewed_at_utc} / {d.hitl_checkpoint.reviewed_at_ist})"
            )
            lines.append(f"  * Reviewer Sign-Off Note : {d.hitl_checkpoint.reviewer_notes}")

    lines.append("-" * 100)
    lines.append("RISK FLAGS & POLICY EXCEPTIONS:")
    if d.risk_flags:
        for fl in d.risk_flags:
            lines.append(f"  * [{fl.severity}] ({fl.rule_id}) {fl.message}")
    else:
        lines.append("  * None")

    lines.append("\nDOCUMENT CHECKLIST (COMPLETED VS. PENDING / TO BE REQUESTED):")
    lines.append("  [COMPLETED / VERIFIED FROM SUBMISSION]")
    if d.documents.completed:
        for doc in d.documents.completed:
            lines.append(f"    [x] {doc}")
    else:
        lines.append("    [x] None verified from initial text")

    lines.append("  [PENDING / MANDATORY TO BE REQUESTED PRE-OFFER]")
    if d.documents.pending_to_request:
        for doc in d.documents.pending_to_request:
            lines.append(f"    [ ] {doc}")
    else:
        lines.append("    [ ] None outstanding")

    lines.append("\nUNDERWRITER RECOMMENDATIONS & NEXT ACTIONS:")
    for act in d.recommendations_and_actions:
        lines.append(f"  * {act}")

    lines.extend([
        "\nDETAILED UNDERWRITER CREDIT COMMENTARY:",
        d.underwriter_commentary,
        "-" * 100,
        "PIPELINE EXECUTION & FINOPS TELEMETRY:",
    ])
    for telem in d.node_telemetry:
        tok_str = (
            f"{telem.prompt_tokens} prompt + {telem.completion_tokens} completion tokens"
            if (telem.prompt_tokens or telem.completion_tokens)
            else "0 tokens"
        )
        model_tag = f" ({telem.model_used})" if telem.model_used else ""
        lines.append(f"  * {telem.node_name:<22}: {telem.latency_ms:>4} ms | {tok_str}{model_tag}")

    lines.append(
        f"  * {'TOTAL PIPELINE':<22}: {d.total_latency_ms:>4} ms | {d.total_tokens} total tokens"
    )
    lines.append("=" * 100 + "\n")
    return "\n".join(lines)


def export_decisions_to_csv(decisions: List[UnderwritingDecision], csv_path: Path) -> None:
    """Writes structured underwriting decisions to an auditable CSV compliance log."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "timestamp_utc",
        "timestamp_ist",
        "thread_id",
        "policy_version",
        "submission_channel",
        "case_reference",
        "applicant_name",
        "final_decision",
        "ltv_pct",
        "stressed_rate_pct",
        "calculated_icr_pct",
        "required_icr_pct",
        "ci_coverage_ratio",
        "guardrail_status",
        "pii_entities_masked",
        "hitl_triggered",
        "hitl_reviewer",
        "hitl_decision",
        "cited_rules",
        "risk_flags",
        "completed_docs",
        "pending_docs",
        "recommendations_actions",
        "underwriter_summary",
        "total_latency_ms",
        "total_tokens",
    ]

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for d in decisions:
            writer.writerow(
                {
                    "timestamp_utc": d.timestamp_utc,
                    "timestamp_ist": d.timestamp_ist,
                    "thread_id": d.thread_id,
                    "policy_version": d.policy_version,
                    "submission_channel": d.submission_channel,
                    "case_reference": d.case_reference,
                    "applicant_name": d.applicant_name,
                    "final_decision": d.final_decision,
                    "ltv_pct": d.ltv_pct if d.ltv_pct is not None else "",
                    "stressed_rate_pct": d.stressed_rate_pct if d.stressed_rate_pct is not None else "",
                    "calculated_icr_pct": d.calculated_icr_pct if d.calculated_icr_pct is not None else "",
                    "required_icr_pct": d.required_icr_pct if d.required_icr_pct is not None else "",
                    "ci_coverage_ratio": d.ci_coverage_ratio if d.ci_coverage_ratio is not None else "",
                    "guardrail_status": "CLEAR" if d.guardrail_audit.prompt_injection_clear else "BLOCKED",
                    "pii_entities_masked": d.guardrail_audit.pii_entities_masked,
                    "hitl_triggered": d.hitl_checkpoint.triggered,
                    "hitl_reviewer": d.hitl_checkpoint.reviewer_id or "",
                    "hitl_decision": d.hitl_checkpoint.status,
                    "cited_rules": " | ".join(d.cited_rules),
                    "risk_flags": " | ".join(f"[{fl.severity}] {fl.rule_id}: {fl.message}" for fl in d.risk_flags),
                    "completed_docs": " | ".join(d.documents.completed),
                    "pending_docs": " | ".join(d.documents.pending_to_request),
                    "recommendations_actions": " | ".join(d.recommendations_and_actions),
                    "underwriter_summary": d.underwriter_commentary.replace("\n", " "),
                    "total_latency_ms": d.total_latency_ms,
                    "total_tokens": d.total_tokens,
                }
            )


def export_decisions_to_txt(decisions: List[UnderwritingDecision], txt_path: Path) -> None:
    """Writes human-readable structured credit memos with dual UTC and IST timestamps."""
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
    header = (
        f"UK SBTL UNDERWRITING & RISK APPETITE REPORT ({len(decisions)} CASE(S))\n"
        f"Generated : {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')} | {now_ist.strftime('%Y-%m-%d %H:%M:%S IST')}\n\n"
    )
    body = "\n".join(format_decision_report(d) for d in decisions)
    txt_path.write_text(header + body, encoding="utf-8")


def resolve_case_files(args: argparse.Namespace) -> List[Path]:
    if args.file:
        target = Path(args.file)
        if not target.exists():
            raise FileNotFoundError(f"Case file not found: {target}")
        return [target]

    if not CASES_DIR.exists():
        raise FileNotFoundError(f"Sample cases directory not found: {CASES_DIR}")

    files = sorted(p for p in CASES_DIR.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_CASE_EXTS)
    if args.latest:
        files = sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[: args.latest]
    elif args.limit:
        files = files[: args.limit]
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="UK SBTL Risk Appetite & Triage Engine (v2.1)")
    parser.add_argument("--file", type=str, help="Path to a broker submission (.txt, .pdf, .png, .jpg, .jpeg)")
    parser.add_argument("--latest", type=int, help="Process only the N most recently modified case files")
    parser.add_argument("--limit", type=int, help="Process only the first N case files")
    parser.add_argument(
        "--clearance",
        type=int,
        default=2,
        choices=[1, 2, 3],
        help="RBAC policy clearance tier (1=Junior UW, 2=Standard UW, 3=Senior Mandate/Sanctions)",
    )
    parser.add_argument(
        "--decompose",
        action="store_true",
        help="Enable multi-exception sub-query decomposition during Hybrid RAG retrieval",
    )
    parser.add_argument("--policy-version", type=str, default=None, help="Pin retrieval to a specific policy version")
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Pause at LangGraph HITL checkpoints for interactive terminal approval/rejection",
    )
    parser.add_argument("--reindex", action="store_true", help="Force ChromaDB policy re-indexing")
    args = parser.parse_args()

    case_files = resolve_case_files(args)
    if not case_files:
        print("No supported case files (.txt, .pdf, .png, .jpg, .jpeg) found to evaluate.")
        return

    orchestrator = UnderwritingOrchestrator(force_reindex=args.reindex)
    decisions: List[UnderwritingDecision] = []

    print(f"\n=== UK SBTL RISK APPETITE ENGINE v2.1 ({len(case_files)} CASE(S)) ===\n", flush=True)

    for idx, case_file in enumerate(case_files, start=1):
        print(f"[{idx}/{len(case_files)}] Evaluating {case_file.name}...", flush=True)
        raw_notes = (
            case_file.read_text(encoding="utf-8")
            if case_file.suffix.lower() == ".txt"
            else BrokerDocumentParser().parse_file(case_file)
        )

        decision, state = orchestrator.run_case(
            broker_notes=raw_notes,
            submission_channel=f"cli ({case_file.name})",
            auto_approve_refers=not args.interactive,
            user_clearance=args.clearance,
            decompose_queries=args.decompose,
            policy_version=args.policy_version,
        )

        # If --interactive is enabled and LangGraph paused before hitl_gate:
        if decision is None and args.interactive:
            tid = state["thread_id"]
            reasons = state["hitl_checkpoint"].trigger_reasons
            print(f"\n  [HITL CHECKPOINT PAUSED] Thread: {tid}")
            print(f"  Trigger Reason(s): {', '.join(reasons)}")
            choice = ""
            while choice not in ("approve", "reject"):
                choice = input("  > Senior Underwriter Decision [approve / reject]: ").strip().lower()
            note = input("  > Reviewer Sign-Off Note: ").strip() or "Reviewed and signed off via CLI."
            decision = orchestrator.resume_hitl(
                thread_id=tid,
                reviewer_id="ashish.mall@underwriting.uk",
                decision="APPROVE" if choice == "approve" else "REJECT",
                reviewer_notes=note,
            )

        if decision:
            decisions.append(decision)
            print(format_decision_report(decision), flush=True)

    export_decisions_to_csv(decisions, AUDIT_CSV_PATH)
    export_decisions_to_txt(decisions, REPORT_TXT_PATH)
    print(f"CSV audit log saved to : {AUDIT_CSV_PATH}")
    print(f"TXT report saved to    : {REPORT_TXT_PATH}")


if __name__ == "__main__":
    main()
