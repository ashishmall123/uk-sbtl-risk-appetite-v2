# UK SBTL Risk Appetite & Triage Engine (`v2.1`)

An enterprise-grade, pure-Python Generative AI underwriting triage engine for **UK Specialist Buy-to-Let (SBTL)** mortgage applications. It pairs **deterministic UK credit-risk math** (`AppetiteEngine`) with a **stateful LangGraph HITL workflow**, **Matryoshka `768d` MRL Parent-Child Hybrid RAG**, **Pre-Retrieval RBAC**, **Multimodal Document Ingestion**, and **Responsible AI Guardrails**.

---

## Core Architecture & Engineering Highlights

```text
Broker Note (.txt / .pdf / .png / .jpg)
       │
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
│  • Multi-Provider LLMRouter (Exponential Backoff + Failover)│
│  • Multimodal Vision/PDF Parsing (src/doc_parser.py)        │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 3: AppetiteEngine (100% Deterministic Credit Math)     │
│  • LTV, Stressed Pay-Rate (+2.0% / 5.5% floor), ICR (125%   │
│    SPV Ltd Co vs. 140% Individual), C&I Coverage, Knockouts │
└──────┬──────────────────────────────────────────────────────┘
       │
       ├──► REFER_PENDING_HITL ──► Node 3b: LangGraph HITL Gate (interrupt_before)
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 4: HybridExplainableRetriever (v2.1)                   │
│  • Matryoshka 768d MRL Embeddings (uk_sbtl_policies_v2_1)   │
│  • Parent-Child Hierarchical Policy Chunking                │
│  • Pre-Retrieval RBAC Metadata Filter (min_clearance)       │
│  • Multi-Exception Sub-Query Decomposition                  │
│  • Dense + BM25Okapi RRF Fusion + MiniLM Cross-Encoder      │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Node 5: Commentary & Citation Verification                  │
│  • Versioned Prompts (src/prompts.py)                       │
│  • Post-Flight Citation Faithfulness Audit ([RULE_*])       │
│  • Local PII Vault Re-Hydration + FinOps Telemetry          │
└─────────────────────────────────────────────────────────────┘