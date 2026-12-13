import os
import re
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

from src.ingestion import PolicyIngestionPipeline
from src.schemas import PolicyChunk

load_dotenv()

EMBED_MODEL = "gemini-embedding-001"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class HybridExplainableRetriever:
    """Two-stage retrieval: Triggered Rule Hydration + ChromaDB Dense & BM25 Lexical RRF -> Cross-Encoder Re-Ranking."""

    def __init__(self, force_reindex: bool = False):
        self.ingestion = PolicyIngestionPipeline()
        self.all_chunks: List[PolicyChunk] = self.ingestion.sync_index(force_reindex=force_reindex)
        self.chunk_by_id: Dict[str, PolicyChunk] = {c.rule_id: c for c in self.all_chunks}

        # Build BM25 sparse lexical index
        self.corpus_ids = [c.rule_id for c in self.all_chunks]
        tokenized_corpus = [self._tokenize(c.content) for c in self.all_chunks]
        self.bm25 = BM25Okapi(tokenized_corpus)

        self.genai_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.reranker = CrossEncoder(RERANK_MODEL)

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        return re.findall(r"[a-z0-9_]+", text.lower())

    def _embed_query(self, query: str) -> Tuple[List[float], int]:
        resp = self.genai_client.models.embed_content(
            model=EMBED_MODEL,
            contents=query,
            config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
        )
        est_tokens = max(1, len(query.split()))
        return resp.embeddings[0].values, est_tokens

    def _hydrate_triggered_rules(self, triggered_rule_ids: Optional[List[str]]) -> List[PolicyChunk]:
        """Directly fetches exact PolicyChunks for all rule_ids already flagged by Node 3."""
        if not triggered_rule_ids:
            return []
        hydrated: List[PolicyChunk] = []
        seen = set()
        for rid in triggered_rule_ids:
            if rid in self.chunk_by_id and rid not in seen:
                # Assign top priority rerank_score (10.0) so deterministic triggers are never dropped
                hydrated.append(self.chunk_by_id[rid].model_copy(update={"rerank_score": 10.0}))
                seen.add(rid)
        return hydrated

    def retrieve(
        self,
        query: str,
        triggered_rule_ids: Optional[List[str]] = None,
        top_k: int = 8,
        min_rerank_score: float = 0.0,
        stage1_pool: int = 15,
        domain_filter: Optional[str] = None,
    ) -> Tuple[List[PolicyChunk], int]:
        """
        Returns dynamic PolicyChunks (up to top_k) and estimated embedding token usage:
          1. Guarantees inclusion of every rule_id flagged deterministically in Node 3.
          2. Runs Stage 1 (Dense + BM25 RRF) -> Stage 2 (Cross-Encoder) for supporting rules,
             retaining candidates above min_rerank_score (and guaranteeing at least 2 supporting rules).
        """
        # Step 1: Deterministic Hydration of Node 3 triggered rules
        mandatory_chunks = self._hydrate_triggered_rules(triggered_rule_ids)
        seen_ids = {c.rule_id for c in mandatory_chunks}

        query_vec, embed_tokens = self._embed_query(query)

        # Stage 1A: Dense Vector Search in ChromaDB (with optional metadata domain filter)
        where_clause = {"policy_domain": domain_filter} if domain_filter else None
        n_pool = min(stage1_pool, len(self.all_chunks))
        dense_res = self.ingestion.collection.query(
            query_embeddings=[query_vec],
            n_results=n_pool,
            where=where_clause,
        )
        dense_ids = dense_res["ids"][0] if dense_res and dense_res.get("ids") else []

        # Stage 1B: Sparse BM25 Lexical Search
        bm25_scores = self.bm25.get_scores(self._tokenize(query))
        ranked_bm25 = sorted(
            zip(self.corpus_ids, bm25_scores),
            key=lambda x: x[1],
            reverse=True,
        )
        if domain_filter:
            ranked_bm25 = [
                (rid, sc)
                for rid, sc in ranked_bm25
                if self.chunk_by_id[rid].policy_domain == domain_filter
            ]
        sparse_ids = [rid for rid, _ in ranked_bm25[:n_pool]]

        # Stage 1 Merge: Reciprocal Rank Fusion (RRF, k=60)
        rrf_scores: Dict[str, float] = {}
        k = 60
        for rank, rid in enumerate(dense_ids, start=1):
            rrf_scores[rid] = rrf_scores.get(rid, 0.0) + (1.0 / (k + rank))
        for rank, rid in enumerate(sparse_ids, start=1):
            rrf_scores[rid] = rrf_scores.get(rid, 0.0) + (1.0 / (k + rank))

        candidate_ids = sorted(rrf_scores.keys(), key=lambda r: rrf_scores[r], reverse=True)[:n_pool]
        if not candidate_ids:
            candidate_ids = self.corpus_ids[:n_pool]

        # Stage 2: Cross-Encoder Precision Re-Ranking (excluding already-hydrated rules)
        remaining_candidates = [
            self.chunk_by_id[rid] for rid in candidate_ids if rid not in seen_ids
        ]
        supporting_chunks: List[PolicyChunk] = []

        if remaining_candidates:
            pairs = [(query, c.content) for c in remaining_candidates]
            ce_scores = self.reranker.predict(pairs)

            scored_remaining: List[PolicyChunk] = []
            for chunk, score in zip(remaining_candidates, ce_scores):
                scored_remaining.append(
                    chunk.model_copy(update={"rerank_score": round(float(score), 4)})
                )
            scored_remaining.sort(key=lambda c: c.rerank_score or -999.0, reverse=True)

            # Dynamic selection: keep chunks above min_rerank_score, with a floor of 2 supporting chunks
            for idx, chunk in enumerate(scored_remaining):
                if idx < 4 or (chunk.rerank_score is not None and chunk.rerank_score >= min_rerank_score):
                    supporting_chunks.append(chunk)

        final_chunks = (mandatory_chunks + supporting_chunks)[:top_k]
        return final_chunks, embed_tokens