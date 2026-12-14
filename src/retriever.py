import os
import re
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

from src.ingestion import ACTIVE_POLICY_VERSION, MRL_DIMENSIONS, PolicyIngestionPipeline
from src.llm_router import LLMRouter
from src.prompts import get_prompt
from src.schemas import PolicyChunk

load_dotenv()

EMBED_MODEL = "gemini-embedding-001"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class HybridExplainableRetriever:
    """
    Two-stage RBAC-enforced & Version-Scoped Hybrid RAG:
    1. Pre-Retrieval Clearance & Policy Version Gate (min_clearance <= user_clearance, policy_version == target)
    2. Optional Sub-Query Decomposition + Parent-Child ChromaDB (768d MRL) & BM25 RRF
    3. Parent Collapse -> Cross-Encoder Re-Ranking
    """

    def __init__(
        self,
        force_reindex: bool = False,
        router: Optional[LLMRouter] = None,
        policy_version: str = ACTIVE_POLICY_VERSION,
    ):
        self.policy_version = policy_version
        self.ingestion = PolicyIngestionPipeline(policy_version=policy_version)
        self.all_chunks: List[PolicyChunk] = self.ingestion.sync_index(force_reindex=force_reindex)
        self.chunk_by_id: Dict[str, PolicyChunk] = {c.rule_id: c for c in self.all_chunks}

        # Build BM25 sparse lexical index over full parent policy texts
        self.corpus_ids = [c.rule_id for c in self.all_chunks]
        tokenized_corpus = [self._tokenize(c.content) for c in self.all_chunks]
        self.bm25 = BM25Okapi(tokenized_corpus)

        self.genai_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.router = router or LLMRouter(timeout_ms=20000)
        self.decomposer_prompt = get_prompt("subquery_decomposer")
        self.reranker = CrossEncoder(RERANK_MODEL)

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        return re.findall(r"[a-z0-9_]+", text.lower())

    def _embed_query(self, query: str) -> Tuple[List[float], int]:
        resp = self.genai_client.models.embed_content(
            model=EMBED_MODEL,
            contents=query,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=MRL_DIMENSIONS,
            ),
        )
        tok_count = self.router.count_tokens(query, EMBED_MODEL)
        return resp.embeddings[0].values, tok_count

    def decompose_subqueries(self, query: str) -> Tuple[List[str], int]:
        """Splits multi-exception queries into 2-3 targeted risk-dimension sub-queries."""
        try:
            raw, _, p_tok, c_tok, _ = self.router.generate(
                contents=query,
                system_instruction=self.decomposer_prompt.system_prompt,
                temperature=0.0,
                max_output_tokens=180,
            )
            lines = [
                re.sub(r"^[\-\d\.\)\s]+", "", ln).strip()
                for ln in raw.splitlines()
                if ln.strip()
            ]
            unique_subqueries = [q for q in dict.fromkeys([query] + lines[:3]) if q]
            return unique_subqueries, (p_tok + c_tok)
        except Exception:
            return [query], 0

    def _load_historical_chunks(self, target_version: str) -> Dict[str, PolicyChunk]:
        """Reconstructs parent PolicyChunks from ChromaDB metadata if querying an archived policy_version."""
        if target_version == self.policy_version:
            return self.chunk_by_id

        archived = self.ingestion.collection.get(
            where={"policy_version": target_version},
            include=["documents", "metadatas"],
        )
        historical_map: Dict[str, PolicyChunk] = {}
        if archived and archived.get("metadatas"):
            grouped_texts: Dict[str, List[Tuple[int, str, dict]]] = {}
            for doc, meta in zip(archived["documents"], archived["metadatas"]):
                pid = meta.get("parent_rule_id") or meta.get("rule_id", "")
                if pid:
                    grouped_texts.setdefault(pid, []).append((int(meta.get("child_index", 0)), doc, meta))

            for pid, items in grouped_texts.items():
                items.sort(key=lambda x: x[0])
                first_meta = items[0][2]
                merged_content = "\n".join(txt for _, txt, _ in items)
                historical_map[pid] = PolicyChunk(
                    rule_id=pid,
                    policy_domain=first_meta.get("policy_domain", "general"),
                    source_file=first_meta.get("source_file", ""),
                    heading=first_meta.get("heading", pid),
                    content=merged_content,
                    content_hash=first_meta.get("content_hash", ""),
                    policy_version=target_version,
                    min_clearance=int(first_meta.get("min_clearance", 1)),
                )
        return historical_map

    def _hydrate_triggered_rules(
        self,
        triggered_rule_ids: Optional[List[str]],
        user_clearance: int,
        active_chunk_map: Dict[str, PolicyChunk],
    ) -> List[PolicyChunk]:
        """Directly fetches exact PolicyChunks for flagged rule_ids permitted by RBAC clearance."""
        if not triggered_rule_ids:
            return []
        hydrated: List[PolicyChunk] = []
        seen = set()
        for rid in triggered_rule_ids:
            chunk = active_chunk_map.get(rid)
            if chunk and rid not in seen and chunk.min_clearance <= user_clearance:
                hydrated.append(chunk.model_copy(update={"rerank_score": 10.0}))
                seen.add(rid)
        return hydrated

    def retrieve(
        self,
        query: str,
        triggered_rule_ids: Optional[List[str]] = None,
        top_k: int = 8,
        min_rerank_score: float = 0.0,
        stage1_pool: int = 18,
        domain_filter: Optional[str] = None,
        user_clearance: int = 2,
        decompose_queries: bool = False,
        policy_version: Optional[str] = None,
    ) -> Tuple[List[PolicyChunk], int]:
        """
        Executes Version-Pinned & RBAC-filtered Hybrid RAG with Parent-Child collapse.
        Returns: (final_parent_chunks, total_tokens_used)
        """
        target_version = policy_version or self.policy_version
        active_chunk_map = self._load_historical_chunks(target_version)

        mandatory_chunks = self._hydrate_triggered_rules(
            triggered_rule_ids, user_clearance, active_chunk_map
        )
        seen_ids = {c.rule_id for c in mandatory_chunks}

        subqueries, decomp_tokens = (
            self.decompose_subqueries(query) if decompose_queries else ([query], 0)
        )
        total_tokens = decomp_tokens

        # Pre-Retrieval ChromaDB RBAC + Policy Version + optional Domain filter
        chroma_filters: List[dict] = [
            {"min_clearance": {"$lte": user_clearance}},
            {"policy_version": target_version},
        ]
        if domain_filter:
            chroma_filters.append({"policy_domain": domain_filter})
        where_clause = {"$and": chroma_filters}

        rrf_scores: Dict[str, float] = {}
        k = 60
        n_pool = min(stage1_pool, max(1, len(active_chunk_map) * 2))

        # Build version-scoped BM25 index if querying an archived policy edition
        if target_version == self.policy_version:
            bm25_engine = self.bm25
            bm25_ids = self.corpus_ids
        else:
            bm25_ids = list(active_chunk_map.keys())
            bm25_engine = BM25Okapi([self._tokenize(active_chunk_map[r].content) for r in bm25_ids]) if bm25_ids else None

        for subq in subqueries:
            query_vec, embed_tokens = self._embed_query(subq)
            total_tokens += embed_tokens

            # Stage 1A: Child-level Dense Search in ChromaDB -> Parent Collapse
            dense_res = self.ingestion.collection.query(
                query_embeddings=[query_vec],
                n_results=n_pool,
                where=where_clause,
                include=["metadatas"],
            )
            dense_parent_ids: List[str] = []
            if dense_res and dense_res.get("metadatas"):
                for meta in dense_res["metadatas"][0]:
                    pid = meta.get("parent_rule_id") or meta.get("rule_id")
                    if pid and pid in active_chunk_map and pid not in dense_parent_ids:
                        if active_chunk_map[pid].min_clearance <= user_clearance:
                            dense_parent_ids.append(pid)

            # Stage 1B: RBAC & Version-Filtered BM25 Lexical Search
            sparse_parent_ids: List[str] = []
            if bm25_engine and bm25_ids:
                bm25_scores = bm25_engine.get_scores(self._tokenize(subq))
                ranked_bm25 = sorted(
                    zip(bm25_ids, bm25_scores),
                    key=lambda x: x[1],
                    reverse=True,
                )
                for rid, _ in ranked_bm25:
                    chunk = active_chunk_map[rid]
                    if chunk.min_clearance > user_clearance:
                        continue
                    if domain_filter and chunk.policy_domain != domain_filter:
                        continue
                    sparse_parent_ids.append(rid)
                    if len(sparse_parent_ids) >= stage1_pool:
                        break

            for rank, pid in enumerate(dense_parent_ids, start=1):
                rrf_scores[pid] = rrf_scores.get(pid, 0.0) + (1.0 / (k + rank))
            for rank, pid in enumerate(sparse_parent_ids, start=1):
                rrf_scores[pid] = rrf_scores.get(pid, 0.0) + (1.0 / (k + rank))

        candidate_ids = sorted(rrf_scores.keys(), key=lambda r: rrf_scores[r], reverse=True)[:stage1_pool]
        if not candidate_ids:
            candidate_ids = [
                rid
                for rid, ch in active_chunk_map.items()
                if ch.min_clearance <= user_clearance
                and (not domain_filter or ch.policy_domain == domain_filter)
            ][:stage1_pool]

        # Stage 2: Cross-Encoder Re-Ranking over deduplicated Parent PolicyChunks
        remaining_candidates = [
            active_chunk_map[rid] for rid in candidate_ids if rid not in seen_ids
        ]
        supporting_chunks: List[PolicyChunk] = []

        if remaining_candidates:
            pairs = [(query, c.content) for c in remaining_candidates]
            ce_scores = self.reranker.predict(pairs)

            scored_remaining: List[PolicyChunk] = [
                chunk.model_copy(update={"rerank_score": round(float(score), 4)})
                for chunk, score in zip(remaining_candidates, ce_scores)
            ]
            scored_remaining.sort(key=lambda c: c.rerank_score or -999.0, reverse=True)

            for idx, chunk in enumerate(scored_remaining):
                if idx < 4 or (chunk.rerank_score is not None and chunk.rerank_score >= min_rerank_score):
                    supporting_chunks.append(chunk)

        final_chunks = (mandatory_chunks + supporting_chunks)[:top_k]
        return final_chunks, total_tokens