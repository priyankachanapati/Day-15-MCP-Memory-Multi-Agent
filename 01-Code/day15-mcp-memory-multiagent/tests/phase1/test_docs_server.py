"""Phase 1: the FastMCP docs server, exercised through a real MCP ClientSession (in-memory transport).

Offline: the Day 12 retriever runs locally (MiniLM ONNX + ChromaDB); no LLM or network call.
"""

from __future__ import annotations

import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from phase1_mcp import docs_core
from phase1_mcp.docs_server import mcp

pytestmark = pytest.mark.anyio


def payload(res) -> dict:
    """Tool result as a dict (structured content when present, otherwise the JSON text content)."""
    return res.structuredContent or json.loads(res.content[0].text)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _tmp_call_log(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCS_SERVER_CALL_LOG", str(tmp_path / "calls.jsonl"))
    return tmp_path / "calls.jsonl"


async def test_lists_exactly_two_read_only_tools_and_one_resource():
    async with create_connected_server_and_client_session(mcp) as client:
        tools = (await client.list_tools()).tools
        assert sorted(t.name for t in tools) == ["get_policy", "search_docs"]
        assert all(t.annotations.readOnlyHint for t in tools)
        search = next(t for t in tools if t.name == "search_docs")
        assert search.inputSchema["required"] == ["query"]
        assert search.inputSchema["properties"]["top_k"]["maximum"] == 8
        resources = (await client.list_resources()).resources
        assert [str(r.uri) for r in resources] == ["docs://policies"]


async def test_search_docs_returns_day12_retriever_results(_tmp_call_log):
    async with create_connected_server_and_client_session(mcp) as client:
        res = await client.call_tool("search_docs", {"query": "How many days of annual leave do I get?", "top_k": 3})
        assert not res.isError
        data = payload(res)
        assert data["has_relevant_context"] is True
        assert len(data["results"]) == 3
        assert data["results"][0]["policy_id"] == "HR-001"
        assert data["results"][0]["similarity"] >= data["results"][1]["similarity"]
    log = [json.loads(line) for line in _tmp_call_log.read_text().splitlines()]
    assert log[-1]["tool"] == "search_docs" and log[-1]["status"] == "ok"


async def test_search_docs_flags_unrelated_question_as_not_relevant():
    out = docs_core.search_docs("What is the boiling point of tungsten on Mars?", 4)
    assert out["has_relevant_context"] is False
    assert not any(r["relevant"] for r in out["results"])


@pytest.mark.parametrize(
    "args", [{"query": ""}, {"query": "x" * 501}, {"query": "leave", "top_k": 0}, {"query": "leave", "top_k": 9}, {}]
)
async def test_search_docs_rejects_invalid_input(args):
    async with create_connected_server_and_client_session(mcp) as client:
        res = await client.call_tool("search_docs", args)
        assert res.isError


async def test_get_policy_returns_full_document():
    async with create_connected_server_and_client_session(mcp) as client:
        res = await client.call_tool("get_policy", {"policy_id": "it-001"})
        assert not res.isError
        data = payload(res)
        assert data["policy_id"] == "IT-001" and data["title"] == "Password and Account Security Policy"
        assert len(data["text"]) > 500


@pytest.mark.parametrize("pid", ["HR-999", "XX-001", "../etc/passwd", "HR001"])
async def test_get_policy_rejects_unknown_or_malformed_ids(pid):
    async with create_connected_server_and_client_session(mcp) as client:
        res = await client.call_tool("get_policy", {"policy_id": pid})
        assert res.isError


async def test_policies_resource_lists_all_six_policies():
    async with create_connected_server_and_client_session(mcp) as client:
        res = await client.read_resource("docs://policies")
        catalogue = json.loads(res.contents[0].text)
        assert [p["policy_id"] for p in catalogue] == ["HR-001", "HR-002", "HR-003", "HR-004", "IT-001", "IT-002"]
        assert all(p["sections"] for p in catalogue)
