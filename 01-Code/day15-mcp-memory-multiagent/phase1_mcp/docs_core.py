"""Transport-independent core of the Phase 1 documentation server: the Day 12 retriever, wrapped.

The Day 12 RAG v1 code (vendor/rag/src, byte-identical to Day 12 commit b366fc8) is used unchanged:
``RAGPipeline`` builds the local MiniLM embedder, the ChromaDB store and the ``Retriever`` (top-k 4, cosine,
relevance threshold 0.25). Day 15 keeps its own index directory so the Day 12 index is never touched.
This module is also used by the Phase 3 researcher agent, so both share one implementation.
"""

from __future__ import annotations

import dataclasses
import re
from functools import lru_cache
from pathlib import Path

from src.config import load_settings
from src.ingestion import load_documents
from src.rag_pipeline import RAGPipeline

from common.config import PROJECT_ROOT

INDEX_DIR = PROJECT_ROOT / ".chroma-phase1"
POLICY_ID = re.compile(r"^(HR|IT)-\d{3}$")
MAX_QUERY_CHARS = 500
MAX_TOP_K = 8


class DocsInputError(ValueError):
    """Invalid tool input (reported to the MCP client as a tool error)."""


@lru_cache(maxsize=1)
def pipeline() -> RAGPipeline:
    """Day 12 pipeline on a Day 15 index; ingests the 6 policies on first use (idempotent: reset + add)."""
    settings = dataclasses.replace(load_settings(), chroma_dir=INDEX_DIR)
    p = RAGPipeline(settings)
    if p.store.count() == 0:
        p.ingest()
    return p


@lru_cache(maxsize=1)
def documents() -> dict:
    return {d.policy_id: d for d in load_documents(pipeline().settings.policy_dir)}


def validate_query(query: str, top_k: int) -> str:
    if not isinstance(query, str) or not query.strip():
        raise DocsInputError("query must be a non-empty string")
    if len(query) > MAX_QUERY_CHARS:
        raise DocsInputError(f"query is longer than {MAX_QUERY_CHARS} characters")
    if not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        raise DocsInputError(f"top_k must be an integer from 1 to {MAX_TOP_K}")
    return query.strip()


def search_docs(query: str, top_k: int = 4) -> dict:
    """Semantic search with the Day 12 retriever. Chunks below the 0.25 threshold are flagged not relevant."""
    q = validate_query(query, top_k)
    result = pipeline().retriever.retrieve(q, top_k=top_k)
    return {
        "query": q,
        "top_k": top_k,
        "min_similarity": result.min_similarity,
        "has_relevant_context": result.has_relevant_context,
        "results": [
            {
                "rank": c.rank,
                "chunk_id": c.chunk_id,
                "policy_id": c.policy_id,
                "title": c.title,
                "section": c.section,
                "similarity": round(c.similarity, 4),
                "relevant": c.similarity >= result.min_similarity,
                "text": c.text,
            }
            for c in result.chunks
        ],
    }


def get_policy(policy_id: str) -> dict:
    pid = (policy_id or "").strip().upper()
    if not POLICY_ID.match(pid):
        raise DocsInputError("policy_id must look like HR-001 or IT-002")
    doc = documents().get(pid)
    if doc is None:
        raise DocsInputError(f"unknown policy_id {pid}; read docs://policies for the list")
    return {
        "policy_id": doc.policy_id,
        "title": doc.title,
        "department": doc.department,
        "source_file": Path(doc.source_file).name,
        "text": doc.text,
    }


def catalogue() -> list[dict]:
    out = []
    for pid, d in sorted(documents().items()):
        sections = [line[3:].strip() for line in d.text.splitlines() if line.startswith("## ")]
        out.append(
            {
                "policy_id": pid,
                "title": d.title,
                "department": d.department,
                "source_file": Path(d.source_file).name,
                "sections": sections,
            }
        )
    return out
