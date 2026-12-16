# AGENTS.md — `uk-sbtl-risk-appetite-v2` Engineering Guardrails

## Architectural Invariants (Never Violate)
1. **Neuro-Symbolic Separation:** LLMs (`src/extractor.py`, `src/appetite_engine.py`, `src/copilot.py`) must NEVER compute LTV, stressed ICR, C&I coverage, or policy verdicts. All credit math and knockouts live exclusively in deterministic Python (`AppetiteEngine.evaluate_deterministic`).
2. **Strict Citation Grounding:** Every `[RULE_*]` tag in generated commentary or UW Co-Pilot responses must exist in `retrieved_chunks` or `risk_flags`, verified post-flight by `SecurityGuardrails.verify_citations()`.
3. **PII & Injection Isolation:** Untrusted inputs must pass through `SecurityGuardrails.scan_and_redact()` and `wrap_untrusted_input()` before any LLM call. Never log raw `pii_vault` values.
4. **Read-Only UW Co-Pilot:** `src/copilot.py` and `src/mcp_server.py` may inspect `thread_id` state and simulate what-if math, but must NEVER mutate `UnderwritingState` or bypass `hitl_gate`.
5. **Prompt Registry:** Never hardcode system prompts inside node or service modules; load versioned prompts from `src/prompts.py`.

## Verification Gate
Before committing changes, run:
```bash
pytest -v
python eval/evaluate_pipeline.py --calibrate