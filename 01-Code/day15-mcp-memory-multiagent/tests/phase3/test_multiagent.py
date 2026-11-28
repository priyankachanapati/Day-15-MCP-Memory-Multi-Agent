"""Phase 3: LangGraph supervisor + researcher/math workers, and the single-agent baseline. Deterministic: a scripted
router for the supervisor and a scripted chat model for the workers (real Day 12 retriever, real calculator)."""

from __future__ import annotations

import json

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from phase3_multiagent.supervisor import MAX_DECISIONS, Route, build_single, build_team, run_single, run_team
from phase3_multiagent.tools import CalcError, calculate, safe_eval, search_docs


class ScriptedChat(BaseChatModel):
    """Returns pre-written AIMessages in order (shared by both workers); bind_tools is a no-op."""

    replies: list = []
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        msg = self.replies.pop(0)
        return ChatResult(generations=[ChatGeneration(message=msg)])


def call(name, args, i=1):
    return AIMessage("", tool_calls=[{"id": f"c{i}", "name": name, "args": args, "type": "tool_call"}])


class ScriptedRouter:
    def __init__(self, routes):
        self.routes, self.seen = list(routes), []

    def __call__(self, messages):
        self.seen.append(messages)
        return self.routes.pop(0) if self.routes else Route(next="FINISH", reason="script exhausted", final_answer="done")


# ------------------------------------------------------------------ calculator
@pytest.mark.parametrize(
    "expr,value",
    [("20 - 3.5 - 6.25", 10.25), ("(3.5 + 6.25) / 20 * 100", 48.75), ("60 * 4", 240.0), ("2 ^ 10", 1024.0), ("-3 + 5 % 3", -1.0)],
)
def test_calculator_is_exact(expr, value):
    assert safe_eval(expr) == value


@pytest.mark.parametrize("expr", ["__import__('os').system('ls')", "open('x')", "a + 1", "2 ** 1000", "1 / 0", "", "9" * 201])
def test_calculator_never_executes_code_or_unbounded_work(expr):
    with pytest.raises(CalcError):
        safe_eval(expr)


def test_tools_return_json_and_errors_instead_of_raising():
    assert json.loads(calculate.invoke({"expression": "1 +"}))["error"]
    out = json.loads(search_docs.invoke({"query": "How many days of annual leave do I get?"}))
    assert out["results"][0]["policy_id"] == "HR-001"


# ------------------------------------------------------------------ supervisor routing
def test_research_only_question_uses_only_the_researcher():
    worker = ScriptedChat(
        replies=[
            call("search_docs", {"query": "two-week holiday notice"}),
            AIMessage("HR-001 s2: requests of 5+ consecutive days need 21 days' notice."),
        ]
    )
    router = ScriptedRouter(
        [
            Route(next="researcher", reason="policy fact", instruction="Find the notice period for 2 weeks of leave."),
            Route(next="FINISH", reason="answered", final_answer="21 calendar days in advance (HR-001)."),
        ]
    )
    out = run_team(build_team(router, worker), "How far in advance do I have to request a two-week holiday?")
    assert out["workers_used"] == ["researcher"] and out["answer"].startswith("21 calendar days")
    assert [e["node"] for e in out["log"]] == ["supervisor", "researcher", "supervisor"]
    assert out["log"][1]["tool_calls"] == [{"tool": "search_docs", "args": {"query": "two-week holiday notice"}}]


def test_math_only_question_uses_only_the_math_worker_with_the_real_calculator():
    worker = ScriptedChat(replies=[call("calculate", {"expression": "20 - 3.5 - 6.25"}), AIMessage("10.25 days remain.")])
    router = ScriptedRouter(
        [
            Route(next="math", reason="arithmetic", instruction="Compute 20 - 3.5 - 6.25."),
            Route(next="FINISH", reason="done", final_answer="10.25 days remain."),
        ]
    )
    out = run_team(build_team(router, worker), "20 days minus 3.5 and 6.25?")
    assert out["workers_used"] == ["math"]
    tool_msgs = [m for m in worker.seen[-1] if getattr(m, "type", "") == "tool"]
    assert json.loads(tool_msgs[-1].content)["result"] == 10.25


def test_mixed_question_uses_researcher_then_math_and_passes_the_reports_back():
    worker = ScriptedChat(
        replies=[
            AIMessage("HR-003 s5: meals up to USD 60 per day."),
            call("calculate", {"expression": "60 * 4"}),
            AIMessage("60 * 4 = 240"),
        ]
    )
    router = ScriptedRouter(
        [
            Route(next="researcher", reason="need the limit", instruction="Find the daily meal limit."),
            Route(next="math", reason="multiply", instruction="Compute 60 * 4."),
            Route(next="FINISH", reason="done", final_answer="USD 240 (HR-003)."),
        ]
    )
    out = run_team(build_team(router, worker), "Max meal reimbursement for a 4-day trip?")
    assert out["workers_used"] == ["researcher", "math"]
    last_view = router.seen[-1]  # the supervisor saw both worker reports before finishing
    reports = [m for m in last_view if m.type == "human" and m.content.startswith("Report from the")]
    assert [m.name for m in reports] == ["researcher", "math"]  # user-turn reports (post-run-2 fix)


def test_workers_receive_only_the_supervisor_instruction():
    worker = ScriptedChat(replies=[AIMessage("ok")])
    router = ScriptedRouter(
        [Route(next="researcher", reason="r", instruction="ONLY THIS TASK"), Route(next="FINISH", reason="f", final_answer="x")]
    )
    run_team(build_team(router, worker), "the original long question")
    human = [m.content for m in worker.seen[0] if m.type == "human"]
    assert human == ["ONLY THIS TASK"]


def test_supervisor_stops_after_the_decision_limit():
    worker = ScriptedChat(replies=[AIMessage(f"report {i}") for i in range(MAX_DECISIONS)])
    router = ScriptedRouter([Route(next="researcher", reason="loop", instruction="again")] * MAX_DECISIONS)
    out = run_team(build_team(router, worker), "loop forever")
    assert out["log"][-1]["decision"] == "FINISH" and "step limit" in out["answer"]
    assert len(out["workers_used"]) == MAX_DECISIONS


def test_single_agent_baseline_has_all_tools():
    worker = ScriptedChat(
        replies=[call("search_docs", {"query": "meals"}), call("calculate", {"expression": "60*4"}, 2), AIMessage("USD 240")]
    )
    out = run_single(build_single(worker), "meal limit for 4 days?")
    assert [t["tool"] for t in out["tool_calls"]] == ["search_docs", "calculate"] and out["answer"] == "USD 240"


# ------------------------------------------------------------------ regression tests for the post-run fix (Phase 3 run 1)
def test_router_falls_back_when_the_structured_call_fails():
    from phase3_multiagent.supervisor import make_router

    def failing(messages):
        raise RuntimeError("Error code: 400 - tool_use_failed: Tool choice is required, but model did not call a tool")

    r = make_router(failing, lambda m: Route(next="FINISH", reason="fallback", final_answer="ok"))([])
    assert r.reason == "fallback"


def test_a_failing_team_run_keeps_the_partial_worker_selection_log():
    worker = ScriptedChat(replies=[AIMessage("HR-001: 21 days.")])
    calls = {"n": 0}

    def router(messages):
        calls["n"] += 1
        if calls["n"] == 1:
            return Route(next="researcher", reason="policy", instruction="find it")
        raise RuntimeError("provider error")

    out = run_team(build_team(router, worker), "q")
    assert out["answer"] is None and "provider error" in out["error"]
    assert out["workers_used"] == ["researcher"] and [e["node"] for e in out["log"]] == ["supervisor", "researcher"]


def test_supervisor_prompt_requires_finishing_once_reports_answer():
    from phase3_multiagent.supervisor import SUPERVISOR_PROMPT

    assert "Never send a worker a task it has already reported on" in SUPERVISOR_PROMPT
