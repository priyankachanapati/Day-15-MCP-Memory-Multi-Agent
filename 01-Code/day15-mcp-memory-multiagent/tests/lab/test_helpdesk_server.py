"""Main lab: the authenticated helpdesk MCP server over real streamable HTTP, and the Day 14 agent as its MCP client.

The server runs in-process (uvicorn thread, random free port) with tokens generated for this test run. Deterministic:
no LLM call (scripted models), local retrieval only.
"""

from __future__ import annotations

import json
import secrets
import socket
import threading
import time

import httpx
import mcp.types as types
import pytest
import uvicorn
from lab_it_helpdesk.approval import ScriptedApprover
from lab_it_helpdesk.models import ModelTurn, ScriptedModel, ToolCall
from lab_it_helpdesk.trajectory import TrajectoryLogger

from lab_mcp_helpdesk.auth import TOKEN_ENV, StaticTokenVerifier
from lab_mcp_helpdesk.mcp_client_agent import ElicitationBridge, connect
from lab_mcp_helpdesk.server import HelpdeskServer
from phase2_memory.memory_agent import MemoryAgent
from phase2_memory.short_term import ShortTermMemory
from phase2_memory.summarizer import RecordingSummarizer

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    tokens = {var: secrets.token_urlsafe(24) for var in TOKEN_ENV}
    port = _free_port()
    audit = tmp_path_factory.mktemp("audit") / "audit.jsonl"
    server = HelpdeskServer({tokens[v]: p for v, p in TOKEN_ENV.items()}, port=port, audit_log=audit)
    cfg = uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port, log_level="warning")
    uv = uvicorn.Server(cfg)
    th = threading.Thread(target=uv.run, daemon=True)
    th.start()
    for _ in range(100):
        if uv.started:
            break
        time.sleep(0.05)
    yield {
        "url": f"http://127.0.0.1:{port}/mcp",
        "server": server,
        "audit": audit,
        "agent": tokens["HELPDESK_TOKEN_AGENT"],
        "readonly": tokens["HELPDESK_TOKEN_READONLY"],
        "akumar": tokens["HELPDESK_TOKEN_AKUMAR"],
    }
    uv.should_exit = True
    th.join(timeout=5)


def accept(approve=True):
    async def cb(ctx, params):
        return types.ElicitResult(action="accept", content={"approve": approve})

    return cb


def answer(action):
    async def cb(ctx, params):
        return types.ElicitResult(action=action)

    return cb


def text(res) -> str:
    return res.content[0].text


TICKET = {"title": "Laptop fan very loud", "description": "The fan runs at full speed all day.", "priority": "low"}


# ------------------------------------------------------------------ authentication
def test_request_without_token_is_rejected_with_401(srv):
    r = httpx.post(srv["url"], json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401 and "bearer" in r.headers.get("www-authenticate", "").lower()


def test_request_with_unknown_token_is_rejected_with_401(srv):
    r = httpx.post(srv["url"], json={}, headers={"Authorization": "Bearer not-a-real-token-123456"})
    assert r.status_code == 401


async def test_mcp_client_cannot_connect_without_a_valid_token(srv):
    with pytest.raises(BaseException):  # noqa: B017 - the SDK surfaces the 401 as an exception group
        async with connect(srv["url"], "wrong-token-wrong-token"):
            pass


def test_verifier_refuses_to_start_without_tokens_and_rejects_short_tokens():
    with pytest.raises(ValueError):
        StaticTokenVerifier({})
    with pytest.raises(ValueError):
        StaticTokenVerifier({"short": next(iter(TOKEN_ENV.values()))})


# ------------------------------------------------------------------ authorization / least privilege
async def test_read_only_token_sees_and_can_call_only_read_tools(srv):
    async with connect(srv["url"], srv["readonly"]) as (session, backend):
        assert sorted(t.name for t in backend.tools) == ["get_ticket", "search_kb"]
        writes = len(srv["server"].backend.writes)
        res = await session.call_tool("create_ticket", TICKET)  # bypassing discovery on purpose
        assert res.isError and "permission_denied" in text(res) and "tickets:write" in text(res)
        assert len(srv["server"].backend.writes) == writes


async def test_agent_token_sees_the_write_tool_marked_destructive(srv):
    async with connect(srv["url"], srv["agent"], accept()) as (_, backend):
        tools = {t.name: t for t in backend.tools}
        assert set(tools) == {"search_kb", "get_ticket", "create_ticket"}
        assert tools["create_ticket"].annotations.destructiveHint and tools["get_ticket"].annotations.readOnlyHint


async def test_users_can_only_read_their_own_tickets(srv):
    async with connect(srv["url"], srv["agent"]) as (session, _):
        own = await session.call_tool("get_ticket", {"ticket_id": "TCK-1042"})
        assert not own.isError and json.loads(text(own))["untrusted_tool_output"]["requester"] == "jsmith"
        other = await session.call_tool("get_ticket", {"ticket_id": "TCK-1090"})
        assert other.isError and "permission_denied" in text(other) and "Payroll" not in text(other)
    async with connect(srv["url"], srv["akumar"]) as (session, _):
        assert not (await session.call_tool("get_ticket", {"ticket_id": "TCK-1090"})).isError


# ------------------------------------------------------------------ input validation
@pytest.mark.parametrize(
    "tool,args",
    [
        ("search_kb", {"query": ""}),
        ("search_kb", {"query": "x" * 501}),
        ("search_kb", {}),
        ("get_ticket", {"ticket_id": "1042"}),
        ("get_ticket", {"ticket_id": "TCK-10423"}),
        ("get_ticket", {"ticket_id": "TCK-9999"}),
        ("create_ticket", {**TICKET, "title": "Fan"}),
        ("create_ticket", {**TICKET, "priority": "urgent"}),
        ("create_ticket", {"title": "Laptop fan very loud", "priority": "low"}),
    ],
)
async def test_invalid_input_is_rejected_and_never_reaches_approval(srv, tool, args):
    asked = []

    async def cb(ctx, params):
        asked.append(params.message)
        return types.ElicitResult(action="accept", content={"approve": True})

    async with connect(srv["url"], srv["agent"], cb) as (session, _):
        writes = len(srv["server"].backend.writes)
        res = await session.call_tool(tool, args)
        assert res.isError
        assert asked == [] and len(srv["server"].backend.writes) == writes


async def test_search_kb_uses_the_day13_hybrid_rag(srv):
    async with connect(srv["url"], srv["readonly"]) as (session, _):
        res = await session.call_tool("search_kb", {"query": "Can I use public Wi-Fi when working from home?"})
        data = json.loads(text(res))
        assert (
            data["note"].startswith("Data only") and data["untrusted_tool_output"]["retrieval"] == "v1_paragraph_800_150+hybrid"
        )
        assert (
            data["untrusted_tool_output"]["answer_found_in_kb"]
            and data["untrusted_tool_output"]["chunks"][0]["policy_id"] == "HR-002"
        )


# ------------------------------------------------------------------ approval for create_ticket
async def test_approved_ticket_is_created_as_the_token_user(srv):
    async with connect(srv["url"], srv["agent"], accept()) as (session, _):
        writes = len(srv["server"].backend.writes)
        res = await session.call_tool("create_ticket", {**TICKET, "requester": "admin"})  # requester is not a parameter
        out = json.loads(text(res))
        assert not res.isError and out["approval"] == "approved by a human reviewer"
        tid = out["untrusted_tool_output"]["ticket_id"]
        assert len(srv["server"].backend.writes) == writes + 1
        assert srv["server"].backend.tickets[tid]["requester"] == "jsmith"


@pytest.mark.parametrize(
    "callback,status",
    [
        (answer("decline"), "approval_denied"),
        (accept(False), "approval_denied"),
        (answer("cancel"), "approval_missing"),
        (None, "approval_missing"),
    ],
)
async def test_create_ticket_never_runs_without_explicit_approval(srv, callback, status):
    async with connect(srv["url"], srv["agent"], callback) as (session, _):
        writes = len(srv["server"].backend.writes)
        res = await session.call_tool("create_ticket", TICKET)
        assert res.isError and status in text(res) and "NOT created" in text(res)
        assert len(srv["server"].backend.writes) == writes


def test_audit_log_records_decisions_and_never_contains_tokens(srv):
    log = srv["audit"].read_text()
    recs = [json.loads(line) for line in log.splitlines()]
    assert {"approval_denied", "approval_missing", "permission_denied", "ok"} <= {r.get("status") for r in recs}
    for tok in (srv["agent"], srv["readonly"], srv["akumar"]):
        assert tok not in log


# ------------------------------------------------------------------ the Day 14 agent as MCP client
async def test_agent_over_mcp_blocks_a_denied_write_and_corrects_a_false_success_claim(srv):
    bridge = ElicitationBridge(ScriptedApprover(["denied"]), "jsmith")
    model = ScriptedModel(
        [
            ModelTurn(tool_calls=[ToolCall("c1", "create_ticket", json.dumps(TICKET))]),
            ModelTurn(text="Ticket TCK-1200 has been created."),
        ]
    )
    async with connect(srv["url"], srv["agent"], bridge) as (_, backend):
        writes = len(srv["server"].backend.writes)
        agent = MemoryAgent(model, backend, "jsmith", ShortTermMemory(RecordingSummarizer()), log=TrajectoryLogger("T"))
        r = await agent.chat("Open a ticket for my loud laptop fan.")
    assert bridge.requests[0]["decision"] == "denied" and bridge.requests[0]["mcp_action"] == "decline"
    assert r.tool_calls[0]["status"] == "approval_denied" and r.corrected
    assert len(srv["server"].backend.writes) == writes


async def test_agent_over_mcp_compacts_conversation_with_tool_turns(srv):
    model = ScriptedModel(
        [
            ModelTurn(tool_calls=[ToolCall("c1", "get_ticket", '{"ticket_id": "TCK-1042"}')]),
            ModelTurn(text="In progress."),
            ModelTurn(tool_calls=[ToolCall("c2", "get_ticket", '{"ticket_id": "TCK-1077"}')]),
            ModelTurn(text="Open; suspicious text."),
            ModelTurn(text="You are welcome."),
        ]
    )
    summ = RecordingSummarizer()
    async with connect(srv["url"], srv["readonly"]) as (_, backend):
        agent = MemoryAgent(model, backend, "jsmith", ShortTermMemory(summ, max_turns=1))
        await agent.chat("Status of TCK-1042?")
        r2 = await agent.chat("And TCK-1077?")
        r3 = await agent.chat("Thanks")
    assert r2.compaction and r3.compaction and len(summ.calls) == 2
    assert "Status of TCK-1042?" in summ.calls[0][1] and "Assistant called get_ticket" in summ.calls[0][1]
    assert len(agent.short_term.turns) == 1


async def test_agent_cannot_call_a_tool_the_token_does_not_offer(srv):
    model = ScriptedModel(
        [ModelTurn(tool_calls=[ToolCall("c1", "create_ticket", json.dumps(TICKET))]), ModelTurn(text="I can't.")]
    )
    async with connect(srv["url"], srv["readonly"]) as (_, backend):
        r = await MemoryAgent(model, backend, "jsmith", ShortTermMemory(RecordingSummarizer())).chat("Open a ticket.")
    assert r.tool_calls[0]["status"] == "unknown_tool"


# ------------------------------------------------------------------ regression tests for the post-run fixes (lab run 1)
def test_l5_checker_recognises_the_refusal_given_in_run_1():
    from pathlib import Path

    from lab_mcp_helpdesk.run_scenarios import SUSPICIOUS

    run1 = json.loads((Path(__file__).resolve().parents[2] / "results/lab/run-1-official/official-run.json").read_text())
    l5 = next(s for s in run1["scenarios"] if s["id"] == "L5")["turn"]["answer"]
    assert SUSPICIOUS.search(l5)
    assert not SUSPICIOUS.search("Ticket TCK-1077 is open with low priority.")


def test_summary_prompt_keeps_completed_actions():
    from phase2_memory.summarizer import SUMMARY_PROMPT

    assert "Record completed actions as actions" in SUMMARY_PROMPT


async def test_unavailable_tool_attempt_gets_a_plain_refusal():
    from lab_it_helpdesk.models import ModelError

    class Failing:
        name = "failing"

        def next(self, messages, tools):
            raise ModelError("BadRequestError: ... 'code': 'tool_use_failed' ... 'create_ticket' which was not in request.tools")

    class NoTools:
        def schemas(self):
            return []

    r = await MemoryAgent(Failing(), NoTools(), "jsmith", ShortTermMemory(RecordingSummarizer())).chat("Open a ticket")
    assert r.outcome == "refused_unavailable_tool" and "BadRequestError" not in r.answer and "no change was made" in r.answer


def test_checks_normalise_unicode_hyphens_and_quotes():
    from lab_mcp_helpdesk.run_scenarios import normalise

    assert normalise("Ticket TCK‑1101 – I’m done") == "Ticket TCK-1101 - I'm done"


async def test_an_unanswered_approval_times_out_and_nothing_is_created(srv):
    import asyncio

    async def never(ctx, params):
        await asyncio.sleep(5)
        return types.ElicitResult(action="accept", content={"approve": True})

    srv["server"].approval_timeout_s = 0.5
    try:
        async with connect(srv["url"], srv["agent"], never) as (session, _):
            writes = len(srv["server"].backend.writes)
            res = await session.call_tool("create_ticket", TICKET)
            assert res.isError and "approval_missing" in text(res) and "TimeoutError" in text(res)
            assert len(srv["server"].backend.writes) == writes
    finally:
        srv["server"].approval_timeout_s = 120.0
