"""Phase 3 - LangGraph supervisor with two specialist workers, plus a single-agent baseline.

Graph (multi-agent):     START -> supervisor --(route)--> researcher -> supervisor
                                             \\--(route)--> math       -> supervisor
                                             \\--(route)--> END        (FINISH, with the final answer)
* supervisor  LLM with structured output Route{next, reason, instruction, final_answer}: picks ONE worker per step
              with an instruction, or FINISH with the answer composed from the workers' reports. Max 6 decisions.
* researcher  prebuilt ReAct agent (create_react_agent) with search_docs / get_policy (Day 12 retriever)
* math        prebuilt ReAct agent with the safe calculator
Workers only see the supervisor's instruction (not the whole conversation) and return a short report.
Every decision and worker run is logged (worker selection log). Single-agent baseline: one ReAct agent with all tools.
"""

from __future__ import annotations

import json
import operator
import time
from typing import Annotated, Literal, TypedDict

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import create_react_agent
from pydantic import BaseModel, Field

from common.config import LLM_MODEL

from .tools import MATH_TOOLS, RESEARCH_TOOLS

MAX_DECISIONS = 6

SUPERVISOR_PROMPT = """You are the supervisor of a small team that answers employee questions for Brightlake Systems.
Workers:
- researcher: looks up company HR/IT policy documents. Use it for any fact about company rules, limits or numbers.
- math: does exact arithmetic with a calculator. Use it for any calculation, including on numbers the researcher found.
Each step, choose ONE worker and give it a precise, self-contained instruction (include any numbers it needs), or
choose FINISH when the workers' reports fully answer the question. Never do arithmetic or invent policy facts yourself.
When you choose FINISH, write final_answer for the employee: short, citing policy ids, using only the workers' reports.
Worker reports arrive as messages starting "Report from the ... worker". As soon as the reports contain everything the
question asks for, choose FINISH. Never send a worker a task it has already reported on."""

RESEARCHER_PROMPT = (
    "You are the research specialist. Use search_docs (and get_policy if needed) to find the policy text "
    "that answers the instruction. Report the facts with their policy id and section. Do not calculate."
)
MATH_PROMPT = (
    "You are the math specialist. Use the calculate tool for every calculation (never compute in your head). "
    "Report each result with the expression you used."
)
SINGLE_PROMPT = (
    "You answer employee questions for Brightlake Systems. Use search_docs / get_policy for company policy "
    "facts (cite the policy id) and calculate for every calculation. Answer briefly."
)


class Route(BaseModel):
    next: Literal["researcher", "math", "FINISH"] = Field(description="The worker to act next, or FINISH.")
    reason: str = Field(description="One sentence: why this choice.")
    instruction: str = Field(default="", description="Self-contained task for the chosen worker (empty for FINISH).")
    final_answer: str = Field(default="", description="The answer for the employee, only when next is FINISH.")


class TeamState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    decisions: int
    route: dict
    log: Annotated[list[dict], operator.add]


class UsageTracker(BaseCallbackHandler):
    """Counts model calls and tokens for every LLM call in a run (supervisor and workers)."""

    def __init__(self):
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def on_llm_end(self, response, **kwargs):
        self.calls += 1
        for gens in response.generations:
            for g in gens:
                um = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                self.prompt_tokens += um.get("input_tokens", 0)
                self.completion_tokens += um.get("output_tokens", 0)

    def as_dict(self):
        return {"model_calls": self.calls, "prompt_tokens": self.prompt_tokens, "completion_tokens": self.completion_tokens}


def _tool_calls(messages) -> list[dict]:
    return [{"tool": tc["name"], "args": tc["args"]} for m in messages if isinstance(m, AIMessage) for tc in (m.tool_calls or [])]


def build_team(router, worker_model):
    """router: callable(list[messages]) -> Route ; worker_model: a chat model supporting bind_tools."""
    workers = {
        "researcher": create_react_agent(worker_model, RESEARCH_TOOLS, prompt=RESEARCHER_PROMPT),
        "math": create_react_agent(worker_model, MATH_TOOLS, prompt=MATH_PROMPT),
    }

    def supervisor(state: TeamState):
        t0 = time.perf_counter()
        n = state.get("decisions", 0) + 1
        if n > MAX_DECISIONS:
            route = Route(
                next="FINISH",
                reason=f"stopped: more than {MAX_DECISIONS} supervisor decisions",
                final_answer="I could not finish within the step limit; the reports so far are incomplete.",
            )
        else:
            route = router([SystemMessage(SUPERVISOR_PROMPT)] + state["messages"])
        entry = {
            "step": n,
            "node": "supervisor",
            "decision": route.next,
            "reason": route.reason,
            "instruction": route.instruction,
            "ms": round((time.perf_counter() - t0) * 1000),
        }
        out = {"decisions": n, "route": route.model_dump(), "log": [entry]}
        if route.next == "FINISH":
            out["messages"] = [AIMessage(route.final_answer, name="supervisor")]
        return out

    def make_worker(name):
        agent = workers[name]

        def run(state: TeamState):
            t0 = time.perf_counter()
            instr = state["route"]["instruction"] or state["messages"][0].content
            res = agent.invoke({"messages": [HumanMessage(instr)]})
            report = res["messages"][-1].content
            entry = {
                "step": state["decisions"],
                "node": name,
                "instruction": instr,
                "tool_calls": _tool_calls(res["messages"]),
                "report": report,
                "ms": round((time.perf_counter() - t0) * 1000),
            }
            # Reports go back as user-turn messages: with assistant-role reports the supervisor in run 2 kept re-sending
            # an already-answered math task until the step limit (post-run fix).
            return {"messages": [HumanMessage(f"Report from the {name} worker: {report}", name=name)], "log": [entry]}

        return run

    g = StateGraph(TeamState)
    g.add_node("supervisor", supervisor)
    g.add_node("researcher", make_worker("researcher"))
    g.add_node("math", make_worker("math"))
    g.add_edge(START, "supervisor")
    g.add_conditional_edges(
        "supervisor", lambda s: s["route"]["next"], {"researcher": "researcher", "math": "math", "FINISH": END}
    )
    g.add_edge("researcher", "supervisor")
    g.add_edge("math", "supervisor")
    return g.compile()


def build_single(model):
    return create_react_agent(model, RESEARCH_TOOLS + MATH_TOOLS, prompt=SINGLE_PROMPT)


def run_team(team, question: str, tracker: UsageTracker | None = None) -> dict:
    t0 = time.perf_counter()
    cfg = {"callbacks": [tracker], "recursion_limit": 40} if tracker else {"recursion_limit": 40}
    log: list[dict] = []
    state = None
    try:  # stream so that the worker-selection log is kept even if a later step fails
        for state in team.stream(
            {"messages": [HumanMessage(question)], "decisions": 0, "route": {}, "log": []}, cfg, stream_mode="values"
        ):
            log = state.get("log", [])
    except Exception as exc:  # noqa: BLE001
        return {
            "answer": None,
            "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            "log": log,
            "workers_used": [e["node"] for e in log if e["node"] != "supervisor"],
            "seconds": round(time.perf_counter() - t0, 2),
            "usage": tracker.as_dict() if tracker else None,
        }
    return {
        "answer": state["messages"][-1].content,
        "log": log,
        "workers_used": [e["node"] for e in log if e["node"] != "supervisor"],
        "seconds": round(time.perf_counter() - t0, 2),
        "usage": tracker.as_dict() if tracker else None,
    }


def run_single(agent, question: str, tracker: UsageTracker | None = None) -> dict:
    t0 = time.perf_counter()
    cfg = {"callbacks": [tracker], "recursion_limit": 40} if tracker else {"recursion_limit": 40}
    res = agent.invoke({"messages": [HumanMessage(question)]}, cfg)
    return {
        "answer": res["messages"][-1].content,
        "tool_calls": _tool_calls(res["messages"]),
        "seconds": round(time.perf_counter() - t0, 2),
        "usage": tracker.as_dict() if tracker else None,
    }


def live_models():
    """Real models: ChatGroq gpt-oss-120b, temperature 0.

    Supervisor routing uses Groq structured outputs (method="json_schema": the reply is constrained to the Route schema).
    Official run 1 used the default function-calling method; gpt-oss then sometimes answered without calling the
    forced tool and Groq returned 400 tool_use_failed, so every team run failed (post-run fix). If json_schema fails,
    the router retries once with function calling before giving up.
    """
    from langchain_groq import ChatGroq

    from common.config import require_groq_key

    require_groq_key()
    worker = ChatGroq(model=LLM_MODEL, temperature=0, max_retries=2)
    primary = ChatGroq(model=LLM_MODEL, temperature=0, max_retries=2).with_structured_output(Route, method="json_schema")
    fallback = ChatGroq(model=LLM_MODEL, temperature=0, max_retries=2).with_structured_output(Route)
    return make_router(primary.invoke, fallback.invoke), worker


def make_router(primary, fallback):
    """Route with `primary`; on an exception or an unparsed reply, try `fallback` once."""

    def router(messages):
        try:
            r = primary(messages)
            if isinstance(r, Route):
                return r
        except Exception:  # noqa: BLE001 - provider errors such as tool_use_failed
            pass
        return fallback(messages)

    return router


def as_json(obj) -> str:
    return json.dumps(obj, indent=2, default=str)
