"""Phase 1 - FastMCP documentation server over the Day 12 retriever.

    Tools      search_docs(query, top_k=4)  semantic search (Day 12 Retriever: MiniLM + ChromaDB, threshold 0.25)
               get_policy(policy_id)        full text of one policy document
    Resource   docs://policies              JSON catalogue of the 6 policies (id, title, department, sections)

Transport: stdio (the client starts this process and talks JSON-RPC over stdin/stdout). Logs go to stderr and
to results/phase1/docs-server-calls.jsonl (one line per tool call) - stdout is reserved for the protocol.

    python -m phase1_mcp.docs_server                 # started by MCP Inspector / Claude Code
"""

from __future__ import annotations

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from common.config import RESULTS

from . import docs_core

CALL_LOG = RESULTS / "phase1" / "docs-server-calls.jsonl"

mcp = FastMCP(
    "policy-docs",
    instructions="Brightlake Systems HR/IT policy documents. Use search_docs to find relevant passages, "
    "get_policy for a whole policy, and the docs://policies resource for the list of policies.",
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def _log(tool: str, args: dict, status: str, started: float, **extra) -> None:
    log = Path(os.getenv("DOCS_SERVER_CALL_LOG", CALL_LOG))
    log.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "tool": tool,
        "arguments": args,
        "status": status,
        "ms": round((time.perf_counter() - started) * 1000, 1),
        **extra,
    }
    with log.open("a") as f:
        f.write(json.dumps(rec) + "\n")


@mcp.tool(annotations=READ_ONLY)
def search_docs(
    query: str = Field(description="Question or keywords, 1-500 characters.", min_length=1, max_length=500),
    top_k: int = Field(default=4, ge=1, le=8, description="Number of chunks to return (1-8)."),
) -> dict:
    """Search the Brightlake HR/IT policy documents with the Day 12 semantic retriever.

    Returns the top-k chunks with policy id, section, cosine similarity and text. Chunks with similarity below
    0.25 are marked relevant=false; if none is relevant, the documents do not answer the question.
    """
    t0 = time.perf_counter()
    try:
        out = docs_core.search_docs(query, top_k)
    except docs_core.DocsInputError as exc:
        _log("search_docs", {"query": query, "top_k": top_k}, "invalid_input", t0, error=str(exc))
        raise
    _log("search_docs", {"query": query, "top_k": top_k}, "ok", t0, top=[r["chunk_id"] for r in out["results"]])
    return out


@mcp.tool(annotations=READ_ONLY)
def get_policy(
    policy_id: str = Field(description="Policy identifier such as HR-001 or IT-002.", pattern=r"^\s*[A-Za-z]{2}-\d{3}\s*$"),
) -> dict:
    """Return the full text and metadata of one policy document (ids are listed in docs://policies)."""
    t0 = time.perf_counter()
    try:
        out = docs_core.get_policy(policy_id)
    except docs_core.DocsInputError as exc:
        _log("get_policy", {"policy_id": policy_id}, "invalid_input", t0, error=str(exc))
        raise
    _log("get_policy", {"policy_id": policy_id}, "ok", t0, chars=len(out["text"]))
    return out


@mcp.resource(
    "docs://policies",
    name="policy-catalogue",
    mime_type="application/json",
    description="Catalogue of the policy documents: id, title, department, file and section headings.",
)
def policies() -> str:
    return json.dumps(docs_core.catalogue(), indent=2)


def main() -> None:
    docs_core.pipeline()  # build/load the index before the first request
    mcp.run("stdio")


if __name__ == "__main__":
    main()
