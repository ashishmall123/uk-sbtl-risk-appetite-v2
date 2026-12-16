# UK SBTL Risk Appetite & Triage Engine (`v2.2`)

An enterprise-grade, pure-Python Generative AI underwriting triage engine for **UK Specialist Buy-to-Let (SBTL)** mortgage applications. It pairs **deterministic UK credit-risk math** (`AppetiteEngine`) with a **stateful LangGraph HITL workflow**, **L2-Normalized Matryoshka `768d` MRL Parent-Child Hybrid RAG**, **Pre-Retrieval RBAC**, **Per-Page Multimodal Document Ingestion**, a **Read-Only Thread-Scoped UW Co-Pilot**, and **Responsible AI Guardrails**.

---

## Core Architecture & Engineering Highlights

```text
Broker Note (.txt / .pdf / .png / .jpg)
       │
       ├──► BrokerDocumentParser (src/doc_parser.py)
       │     • Per-page digital pypdf vs. targeted Gemini Vision OCR (<50 chars/page)
       │     • Pre-flight context-window token budget guard + <untrusted_document_attachment> fencing
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 1: SecurityGuardrails (Pre-Flight)                     │
│  • Regex Prompt-Injection Scanner (SEC_GUARD_01)            │
│  • Local PII Redaction & Vault Re-Hydration                 │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 2: FactExtractor (Pydantic v2 Structured Output)       │
│  • Multi-Provider LLMRouter (Backoff + Circuit-Breaker)     │
│  • Versioned Prompt Registry (extractor_v2.2)               │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 3: AppetiteEngine (Deterministic Credit Math)          │
│  • LTV, Stressed Pay-Rate (+2.0% / 5.5% floor), ICR (125%   │
│    SPV Ltd Co vs. 140% Individual), C&I Coverage, Knockouts │
└──────┬──────────────────────────────────────────────────────┘
       │
       ├──► REFER_PENDING_HITL ──► Node 3b: LangGraph HITL Gate (interrupt_before, idempotent)
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 4: HybridExplainableRetriever (v2.2)                   │
│  • L2-Normalized Matryoshka 768d MRL (uk_sbtl_policies_v2_1)│
│  • Parent-Child Hierarchical Policy Chunking                │
│  • Pre-Retrieval RBAC Metadata Filter (min_clearance)       │
│  • Multi-Exception Sub-Query Decomposition                  │
│  • Dense + BM25Okapi RRF + MiniLM Cross-Encoder + LRU Cache │
│  • Sub-Span Telemetry (embed_ms, bm25_ms, rerank_ms)        │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 5: Commentary, Conflict Precedence & FinOps Telemetry  │
│  • Versioned Prompts (commentary_v2.2 + conflict tie-breaker)│
│  • Post-Flight Citation Faithfulness Audit ([RULE_*])       │
│  • Local PII Vault Re-Hydration + USD FinOps Cost Tracking  │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Post-Triage Diagnostic Layer: UnderwriterCopilot            │
│  • Read-only thread-scoped inspection (src/copilot.py)      │
│  • Deterministic what-if math simulator + loop/cycle guards │
│  • Hybrid rolling summary + 4-turn sliding-window memory    │
└─────────────────────────────────────────────────────────────┘