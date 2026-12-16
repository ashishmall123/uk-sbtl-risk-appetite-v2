import hashlib
import math
import os
import re
from pathlib import Path
from typing import Dict, List

import chromadb
from dotenv import load_dotenv
from google import genai
from google.genai import types
from llama_index.core import Document
from llama_index.core.node_parser import MarkdownNodeParser

from src.schemas import PolicyChunk

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
POLICY_DIR = PROJECT_ROOT / "policy_docs"
CHROMA_DIR = PROJECT_ROOT / "chroma_db"
COLLECTION_NAME = "uk_sbtl_policies_v2_1"
EMBED_MODEL = "gemini-embedding-001"
MRL_DIMENSIONS = 768  # Matryoshka Representation Learning (4x smaller than 3072d)
ACTIVE_POLICY_VERSION = os.getenv("ACTIVE_POLICY_VERSION", "2026.12")


def infer_policy_domain(filename: str) -> str:
    stem = filename.lower()
    if "portfolio" in stem:
        return "portfolio"
    if "property" in stem or "hmo" in stem or "mufb" in stem:
        return "property"
    if "credit" in stem or "borrower" in stem or "spv" in stem:
        return "credit"
    if "affordability" in stem or "icr" in stem or "stress" in stem:
        return "affordability"
    if "product" in stem or "ltv" in stem:
        return "product"
    return "general"


def infer_min_clearance(rule_id: str, text: str) -> int:
    """Assigns numeric RBAC clearance: 1=broker_support, 2=underwriter, 3=senior_underwriter."""
    lowered = f"{rule_id} {text}".lower()
    if any(k in lowered for k in ("sanction", "fraud", "pep", "override", "senior underwriter", "hitl", "aml")):
        return 3
    if any(k in lowered for k in ("bankruptcy", "iva", "ccj", "arrears", "tier 2", "stress", "exception")):
        return 2
    return 1


def split_child_chunks(text: str, max_words: int = 160, overlap_words: int = 35) -> List[str]:
    """Splits a parent rule block into overlapping child passages for sharper semantic recall."""
    words = text.split()
    if len(words) <= max_words:
        return [text]

    children: List[str] = []
    step = max(1, max_words - overlap_words)
    for start in range(0, len(words), step):
        slice_words = words[start : start + max_words]
        children.append(" ".join(slice_words))
        if start + max_words >= len(words):
            break
    return children


class PolicyIngestionPipeline:
    """Versioned Parent-Child Hierarchical Chunking + Matryoshka 768d MRL + RBAC metadata indexing."""

    def __init__(
        self,
        policy_dir: Path = POLICY_DIR,
        chroma_dir: Path = CHROMA_DIR,
        policy_version: str = ACTIVE_POLICY_VERSION,
    ):
        self.policy_dir = policy_dir
        self.chroma_dir = chroma_dir
        self.policy_version = policy_version
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.chroma_client = chromadb.PersistentClient(path=str(self.chroma_dir))
        self.collection = self.chroma_client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def _l2_normalize(vec: List[float]) -> List[float]:
        norm = math.sqrt(sum(x * x for x in vec))
        if norm <= 1e-12:
            return vec
        return [x / norm for x in vec]

    def parse_policy_documents(self) -> List[PolicyChunk]:
        if not self.policy_dir.exists():
            raise FileNotFoundError(f"Policy directory not found: {self.policy_dir}")

        parser = MarkdownNodeParser()
        chunks: List[PolicyChunk] = []

        for md_file in sorted(self.policy_dir.glob("*.md")):
            raw_md = md_file.read_text(encoding="utf-8")
            doc = Document(text=raw_md, metadata={"source_file": md_file.name})
            nodes = parser.get_nodes_from_documents([doc])

            for node in nodes:
                text = node.get_content().strip()
                if not text:
                    continue
                rule_match = re.search(r"(RULE_[A-Z0-9_]+)", text)
                if not rule_match:
                    continue

                rule_id = rule_match.group(1)
                first_line = text.splitlines()[0].lstrip("#").strip()
                clearance = infer_min_clearance(rule_id, text)
                domain = infer_policy_domain(md_file.name)
                hash_payload = f"{self.policy_version}|{clearance}|{domain}|{text}"
                content_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()

                chunks.append(
                    PolicyChunk(
                        rule_id=rule_id,
                        policy_domain=domain,
                        source_file=md_file.name,
                        heading=first_line,
                        content=text,
                        content_hash=content_hash,
                        policy_version=self.policy_version,
                        min_clearance=clearance,
                    )
                )
        return chunks

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        response = self.client.models.embed_content(
            model=EMBED_MODEL,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_DOCUMENT",
                output_dimensionality=MRL_DIMENSIONS,
            ),
        )
        return [self._l2_normalize(list(emb.values)) for emb in response.embeddings]

    def sync_index(self, force_reindex: bool = False) -> List[PolicyChunk]:
        """Incrementally embeds version-namespaced child sub-chunks using L2-normalized Matryoshka 768d vectors."""
        parsed_chunks = self.parse_policy_documents()
        existing = self.collection.get(
            where={"policy_version": self.policy_version},
            include=["metadatas"],
        )
        existing_hashes: Dict[str, str] = {}

        if existing and existing.get("ids"):
            for meta in existing["metadatas"]:
                parent_id = meta.get("parent_rule_id") or meta.get("rule_id", "")
                if parent_id:
                    existing_hashes[parent_id] = meta.get("content_hash", "")

        to_upsert_parents: List[PolicyChunk] = [
            c for c in parsed_chunks if force_reindex or existing_hashes.get(c.rule_id) != c.content_hash
        ]

        if to_upsert_parents:
            child_ids: List[str] = []
            child_texts: List[str] = []
            child_metas: List[dict] = []

            for parent in to_upsert_parents:
                sub_passages = split_child_chunks(parent.content)
                for idx, passage in enumerate(sub_passages):
                    child_ids.append(f"{self.policy_version}::{parent.rule_id}::c{idx}")
                    child_texts.append(f"[{self.policy_version}] {parent.heading}\n{passage}")
                    child_metas.append(
                        {
                            "parent_rule_id": parent.rule_id,
                            "rule_id": parent.rule_id,
                            "child_index": idx,
                            "policy_version": self.policy_version,
                            "policy_domain": parent.policy_domain,
                            "source_file": parent.source_file,
                            "heading": parent.heading,
                            "content_hash": parent.content_hash,
                            "min_clearance": parent.min_clearance,
                        }
                    )

            embeddings = self._embed_texts(child_texts)
            self.collection.upsert(
                ids=child_ids,
                embeddings=embeddings,
                documents=child_texts,
                metadatas=child_metas,
            )

        return parsed_chunks