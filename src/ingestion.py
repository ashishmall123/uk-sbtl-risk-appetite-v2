import hashlib
import os
import re
from pathlib import Path
from typing import List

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
COLLECTION_NAME = "uk_sbtl_policies_v2"
EMBED_MODEL = "gemini-embedding-001"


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


class PolicyIngestionPipeline:
    """LlamaIndex MarkdownNodeParser + SHA-256 incremental indexing into persistent ChromaDB."""

    def __init__(self, policy_dir: Path = POLICY_DIR, chroma_dir: Path = CHROMA_DIR):
        self.policy_dir = policy_dir
        self.chroma_dir = chroma_dir
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.chroma_client = chromadb.PersistentClient(path=str(self.chroma_dir))
        self.collection = self.chroma_client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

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
                content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

                chunks.append(
                    PolicyChunk(
                        rule_id=rule_id,
                        policy_domain=infer_policy_domain(md_file.name),
                        source_file=md_file.name,
                        heading=first_line,
                        content=text,
                        content_hash=content_hash,
                    )
                )
        return chunks

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        response = self.client.models.embed_content(
            model=EMBED_MODEL,
            contents=texts,
            config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
        )
        return [emb.values for emb in response.embeddings]

    def sync_index(self, force_reindex: bool = False) -> List[PolicyChunk]:
        """Incrementally embeds only new or modified rules based on SHA-256 hash."""
        parsed_chunks = self.parse_policy_documents()
        existing = self.collection.get(include=["metadatas"])
        existing_hashes = {}

        if existing and existing.get("ids"):
            for doc_id, meta in zip(existing["ids"], existing["metadatas"]):
                existing_hashes[doc_id] = meta.get("content_hash", "")

        to_upsert: List[PolicyChunk] = []
        for chunk in parsed_chunks:
            if force_reindex or existing_hashes.get(chunk.rule_id) != chunk.content_hash:
                to_upsert.append(chunk)

        if to_upsert:
            embeddings = self._embed_texts([c.content for c in to_upsert])
            self.collection.upsert(
                ids=[c.rule_id for c in to_upsert],
                embeddings=embeddings,
                documents=[c.content for c in to_upsert],
                metadatas=[
                    {
                        "rule_id": c.rule_id,
                        "policy_domain": c.policy_domain,
                        "source_file": c.source_file,
                        "heading": c.heading,
                        "content_hash": c.content_hash,
                    }
                    for c in to_upsert
                ],
            )

        return parsed_chunks