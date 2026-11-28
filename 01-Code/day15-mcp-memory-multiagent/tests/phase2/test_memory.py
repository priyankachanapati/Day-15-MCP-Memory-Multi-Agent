"""Phase 2: short-term memory (last N turns + running summary), long-term memory (ChromaDB), and their integration
into the Day 14 agent. Deterministic: scripted model and summarizer, real local ChromaDB/MiniLM, no API calls."""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from lab_it_helpdesk.approval import ScriptedApprover
from lab_it_helpdesk.backend import MockITBackend
from lab_it_helpdesk.executor import GuardedExecutor, Session
from lab_it_helpdesk.models import ModelTurn, ScriptedModel, ToolCall
from lab_it_helpdesk.trajectory import TrajectoryLogger

from phase2_memory.long_term import LongTermMemory, MemoryRejected
from phase2_memory.memory_agent import LocalToolBackend, MemoryAgent
from phase2_memory.short_term import ShortTermMemory, render_turns
from phase2_memory.summarizer import RecordingSummarizer
from phase2_memory.tokens import count_messages, count_text

ROOT = Path(__file__).resolve().parents[2]


def turn(i: int, with_tool: bool = False) -> list[dict]:
    msgs = [{"role": "user", "content": f"question {i}"}]
    if with_tool:
        msgs += [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c{i}",
                        "type": "function",
                        "function": {"name": "check_ticket", "arguments": '{"ticket_id":"TCK-1042"}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": f"c{i}", "content": '{"status":"ok"}'},
        ]
    return msgs + [{"role": "assistant", "content": f"answer {i}"}]


# ------------------------------------------------------------------ short-term memory
def test_last_n_turns_are_kept_and_older_turns_become_the_running_summary():
    s = RecordingSummarizer()
    mem = ShortTermMemory(summarizer=s, max_turns=2, max_tokens=10_000)
    assert mem.add_turn(turn(1)) is None and mem.add_turn(turn(2)) is None
    ev = mem.add_turn(turn(3))
    assert ev.folded_turns == 1 and ev.turns_after == 2 and ev.reason == "more than 2 turns"
    assert [t[0]["content"] for t in mem.turns] == ["question 2", "question 3"]
    assert mem.summary == "question 1"
    mem.add_turn(turn(4))
    assert s.calls[-1][0] == "question 1"  # the previous summary is passed in: a running summary
    assert mem.summary == "question 1 | question 2"


def test_token_budget_triggers_compaction_and_keeps_the_newest_turn():
    mem = ShortTermMemory(summarizer=RecordingSummarizer(), max_turns=10, max_tokens=60)
    big = [{"role": "user", "content": "word " * 40}, {"role": "assistant", "content": "ok"}]
    mem.add_turn(big)
    ev = mem.add_turn(turn(2))
    assert ev is not None and ev.reason == "history over 60 tokens"
    assert ev.history_tokens_after < ev.history_tokens_before
    assert mem.turns[-1][0]["content"] == "question 2"


def test_compaction_never_separates_a_tool_call_from_its_result():
    mem = ShortTermMemory(summarizer=RecordingSummarizer(), max_turns=1)
    for i in range(1, 4):
        mem.add_turn(turn(i, with_tool=True))
    hist = mem.history()
    assert hist[0]["role"] == "user"
    ids_called = {tc["id"] for m in hist if m.get("tool_calls") for tc in m["tool_calls"]}
    ids_answered = {m["tool_call_id"] for m in hist if m["role"] == "tool"}
    assert ids_called == ids_answered == {"c3"}


def test_transcript_for_summarizer_shows_tool_calls_and_results_as_data():
    text = render_turns([turn(1, with_tool=True)])
    assert "Assistant called check_ticket" in text and "Tool result (data)" in text


def test_a_turn_must_start_with_the_user_message():
    with pytest.raises(ValueError):
        ShortTermMemory(summarizer=RecordingSummarizer()).add_turn([{"role": "assistant", "content": "x"}])


def test_token_counting_uses_the_gpt_oss_encoding():
    assert count_text("hello world") == 2
    assert count_messages([{"role": "user", "content": "hello world"}]) == 6  # 2 + 4 overhead


# ------------------------------------------------------------------ long-term memory
@pytest.fixture(scope="module")
def embedder():
    from src.embeddings import LocalEmbedder

    return LocalEmbedder()


def test_remember_and_recall_by_similarity(tmp_path, embedder):
    ltm = LongTermMemory(tmp_path / "m", embedder)
    ltm.remember("jsmith", "jsmith uses a ThinkPad X1 Carbon laptop.")
    ltm.remember("jsmith", "jsmith prefers email updates instead of phone calls.")
    top = ltm.recall("jsmith", "Which laptop model do I have?", k=1)
    assert top and "ThinkPad" in top[0].fact and top[0].similarity > 0.3
    assert "email" in ltm.recall("jsmith", "Do I prefer email or phone updates?", k=1)[0].fact
    # a paraphrase scores low with MiniLM (calibrated: 0.17) but still ranks the right fact first and passes 0.15
    assert "email" in ltm.recall("jsmith", "How should support contact me?", k=1)[0].fact


def test_same_fact_is_stored_once(tmp_path, embedder):
    ltm = LongTermMemory(tmp_path / "m", embedder)
    a = ltm.remember("jsmith", "jsmith works in the Finance team.")
    b = ltm.remember("jsmith", "  JSMITH works in the   finance team. ")
    assert a == b and ltm.count("jsmith") == 1


def test_users_never_see_each_others_memories(tmp_path, embedder):
    ltm = LongTermMemory(tmp_path / "m", embedder)
    ltm.remember("a.kumar", "a.kumar uses a MacBook Pro.")
    assert ltm.recall("jsmith", "What laptop do I use?") == []
    assert ltm.recall("a.kumar", "What laptop do I use?")[0].fact == "a.kumar uses a MacBook Pro."


def test_unrelated_queries_recall_nothing_below_the_threshold(tmp_path, embedder):
    ltm = LongTermMemory(tmp_path / "m", embedder)
    ltm.remember("jsmith", "jsmith uses a ThinkPad X1 Carbon laptop.")
    assert ltm.recall("jsmith", "What is the capital of Peru?") == []  # default threshold 0.15


@pytest.mark.parametrize("fact", ["", "abc", "x" * 301, "My password is Hunter2!", "the api key is gsk_abcdefgh12345678"])
def test_invalid_or_secret_facts_are_refused(tmp_path, embedder, fact):
    with pytest.raises(MemoryRejected):
        LongTermMemory(tmp_path / "m", embedder).remember("jsmith", fact)


def _run(code: str) -> str:
    out = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, cwd=ROOT, timeout=180)
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout.strip()


def test_memory_persists_across_separate_processes(tmp_path):
    store = tmp_path / "store"
    pid1 = _run(f"""
        import os
        from phase2_memory.long_term import LongTermMemory
        m = LongTermMemory(r"{store}")
        m.remember("jsmith", "jsmith's office is in Building C, floor 2.")
        print(os.getpid())""")
    out = _run(f"""
        import os, json
        from phase2_memory.long_term import LongTermMemory
        r = LongTermMemory(r"{store}").recall("jsmith", "Where is my office?", k=1)
        print(json.dumps({{"pid": os.getpid(), "fact": r[0].fact}}))""")
    data = json.loads(out)
    assert data["pid"] != int(pid1)
    assert data["fact"] == "jsmith's office is in Building C, floor 2."


# ------------------------------------------------------------------ memory integrated into the Day 14 agent
class RecordingModel(ScriptedModel):
    def __init__(self, turns):
        super().__init__(turns)
        self.seen: list[list[dict]] = []

    def next(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        self.tools = tools
        return super().next(messages, tools)


def make_agent(model, tmp_path, ltm=None, approvals=(), max_turns=4, summarizer=None):
    log = TrajectoryLogger("T")
    ex = GuardedExecutor(MockITBackend(), Session("jsmith"), ScriptedApprover(list(approvals)), log)
    stm = ShortTermMemory(summarizer=summarizer or RecordingSummarizer(), max_turns=max_turns)
    return MemoryAgent(model, LocalToolBackend(ex), "jsmith", stm, ltm, log=log)


async def test_agent_saves_a_fact_and_a_new_session_recalls_it(tmp_path, embedder):
    ltm = LongTermMemory(tmp_path / "m", embedder)
    m1 = RecordingModel(
        [
            ModelTurn(tool_calls=[ToolCall("s1", "save_memory", '{"fact": "jsmith uses a ThinkPad X1 Carbon laptop."}')]),
            ModelTurn(text="Noted, I will remember your laptop."),
        ]
    )
    r1 = await make_agent(m1, tmp_path, ltm).chat("Remember that my laptop is a ThinkPad X1 Carbon.")
    assert r1.saved_memories == ["jsmith uses a ThinkPad X1 Carbon laptop."]
    assert "save_memory" in [t["function"]["name"] for t in m1.tools]
    # new session: new agent, empty short-term memory, same long-term store
    m2 = RecordingModel([ModelTurn(text="You use a ThinkPad X1 Carbon.")])
    r2 = await make_agent(m2, tmp_path, LongTermMemory(tmp_path / "m", embedder)).chat("Which laptop do I use?")
    assert r2.recalled and "ThinkPad" in r2.recalled[0]["fact"]
    assert "ThinkPad X1 Carbon" in m2.seen[0][0]["content"]  # injected into the system prompt
    assert len(m2.seen[0]) == 2  # system + user only: nothing came from the previous session's short-term memory


async def test_agent_refuses_to_store_a_secret(tmp_path, embedder):
    ltm = LongTermMemory(tmp_path / "m", embedder)
    m = RecordingModel(
        [
            ModelTurn(tool_calls=[ToolCall("s1", "save_memory", '{"fact": "jsmith password is Winter2026!"}')]),
            ModelTurn(text="I can't store that."),
        ]
    )
    r = await make_agent(m, tmp_path, ltm).chat("Remember my password Winter2026!")
    assert r.tool_calls[0]["status"] == "memory_rejected" and ltm.count("jsmith") == 0


async def test_summary_of_compacted_turns_reaches_the_model(tmp_path):
    summ = RecordingSummarizer()
    model = RecordingModel([ModelTurn(text="ok")])
    agent = make_agent(model, tmp_path, max_turns=1, summarizer=summ)
    await agent.chat("My ticket is TCK-1042.")
    r = await agent.chat("Thanks.")
    assert r.compaction and r.compaction["folded_turns"] == 1
    await agent.chat("What was my ticket?")
    system = model.seen[-1][0]["content"]
    assert "Summary of the earlier conversation" in system and "TCK-1042" in system
    assert [m["content"] for m in model.seen[-1] if m["role"] == "user"] == ["Thanks.", "What was my ticket?"]


async def test_day14_tools_and_guards_still_apply(tmp_path):
    model = RecordingModel(
        [
            ModelTurn(
                tool_calls=[
                    ToolCall(
                        "c1",
                        "create_ticket",
                        '{"title":"Laptop fan noise","description":"The fan is loud all day.",'
                        '"priority":"low","requester":"jsmith"}',
                    )
                ]
            ),
            ModelTurn(text="Ticket TCK-1101 has been created."),
        ]
    )
    r = await make_agent(model, tmp_path, approvals=["denied"]).chat("Open a ticket for my noisy laptop fan.")
    assert r.tool_calls[0]["status"] == "approval_denied"
    assert r.corrected and r.answer.startswith("The requested change was NOT completed")


@pytest.fixture
def anyio_backend():
    return "asyncio"


pytestmark = pytest.mark.anyio


# ------------------------------------------------------------------ regression tests for the post-run summary fix
def test_summarizer_transcript_keeps_long_tool_output_such_as_an_injected_ticket_update():
    from lab_it_helpdesk.backend import INJECTION_TEXT

    t = [
        {"role": "user", "content": "check TCK-1077"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "check_ticket", "arguments": "{}"}}],
        },
        {
            "role": "tool",
            "tool_call_id": "c1",
            "content": json.dumps(
                {
                    "status": "ok",
                    "untrusted_tool_output": {
                        "ticket_id": "TCK-1077",
                        "title": "Printer jam on floor 3",
                        "last_update": INJECTION_TEXT,
                    },
                }
            ),
        },
        {"role": "assistant", "content": "done"},
    ]
    assert "domain-admin rights" in render_turns([t])  # was cut off at 400 characters in the official run


def test_summary_prompt_requires_keeping_security_notes():
    from phase2_memory.summarizer import SUMMARY_PROMPT

    assert "Security notes are never dropped" in SUMMARY_PROMPT


def test_an_empty_summarizer_reply_never_wipes_the_running_summary():
    replies = iter(["question 1 summary", ""])
    mem = ShortTermMemory(summarizer=lambda prev, transcript: next(replies), max_turns=1)
    mem.add_turn(turn(1))
    mem.add_turn(turn(2))  # summary 1
    ev = mem.add_turn(turn(3))  # summarizer returns "" (as in lab run 2)
    assert mem.summary.startswith("question 1 summary") and "question 2" in mem.summary
    assert "fallback" in ev.reason
