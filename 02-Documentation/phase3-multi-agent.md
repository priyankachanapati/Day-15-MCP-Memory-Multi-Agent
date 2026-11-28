# Phase 3 – Multi-agent systems

## Architectures

| Pattern | How control flows | Good for | Costs / risks |
|---|---|---|---|
| **Supervisor** (built here) | A central LLM picks one worker per step, gives it an instruction, reads its report, and decides again or finishes | Clear specialisation, a single place to log and limit decisions, easy to add workers | Every step adds a supervisor call; the supervisor can mis-route or loop; workers see only what it passes on |
| **Swarm / handoffs** | No central node: the active agent hands the conversation to another agent with a handoff tool, and that agent replies to the user directly | Conversational flows where the right expert changes over time (triage → billing → tech) | Harder to bound and audit; agents must share state and handoff rules; can bounce between agents |
| **Hierarchical** | Supervisors of supervisors: a top-level supervisor delegates to team supervisors, each with its own workers | Large tasks with many tools or domains; keeps each prompt and tool list small | Most calls and latency; errors compound across levels; hardest to debug |

## Implementation (`phase3_multiagent/`)

- `supervisor.py`: LangGraph `StateGraph` with a `supervisor` node and two workers built with
  `langgraph.prebuilt.create_react_agent`: **researcher** (`search_docs`, `get_policy` – the same Day 12 retriever as
  the Phase 1 MCP server) and **math** (`calculate` – safe AST evaluator, never `eval`). The supervisor returns a
  structured `Route{next, reason, instruction, final_answer}`; conditional edges send control to the chosen worker or
  END. Workers get only the supervisor's instruction and report back; at most 6 supervisor decisions.
  Every decision and worker run is written to `worker-selection.jsonl` (step, decision, reason, instruction, tool calls,
  report, ms); a callback counts model calls and tokens.
- Single-agent baseline: one `create_react_agent` with all three tools and the same model.
- `run_prompts.py`: research-only (DEV-01), math-only, mixed (DEV-05-based) prompts through both, checked against
  the policy facts (21 days; 10.25 days and 48.75 %; premium economy allowed and USD 240).

## Runs (real model; all three kept, SHA-256 pinned in `results/phase3/run-*/`)

| Run | Multi-agent correct | Routing as expected | Multi calls / tokens / time | Single correct | Single calls / tokens / time |
|---|---|---|---|---|---|
| 1 – official | **0/3** (every run crashed) | 0/3 | 20 / 12,756 + 3,757 / – | 3/3 | 8 / 5,660 + 861 / 40.8 s |
| 2 – after fix 1 | 2/3 (P2 hit the 6-decision limit) | 3/3 | 39 / 17,534 + 7,067 / 136.3 s | 3/3 | 8 / 5,656 + 826 / 35.1 s |
| 3 – after fix 2 | 3/3 | 1/3 | 23 / 14,394 + 5,096 / 108.4 s | 3/3 | 8 / 5,658 + 856 / 36.2 s |

What happened:
1. **Run 1:** the supervisor used function-calling structured output; gpt-oss sometimes answered without calling the
   forced tool and Groq returned `400 tool_use_failed`, so every team run failed. Fix 1: Groq structured outputs
   (`json_schema`) with a function-calling retry, and the partial worker-selection log kept on failure.
2. **Run 2:** routing was right for all three prompts, but on P2 the supervisor kept re-sending the math task although
   every report already held 10.25 days and 48.75 %; it stopped at the 6-decision limit. Reports were passed back as
   assistant-role messages. Fix 2: reports come back as user-turn messages ("Report from the math worker: …") and the
   prompt says to finish once the reports answer the question and never to repeat a reported task.
3. **Run 3:** all answers correct, but the supervisor departed from its own rules: on P2 it first asked the researcher
   for a policy citation and did part of the arithmetic itself; on P3 it computed 60 × 4 itself instead of calling the
   math worker. The answers are right, but those numbers were not produced by the calculator.

## Single agent vs multi-agent: trade-offs measured here

| Dimension | Single agent | Supervisor team (run 3) |
|---|---|---|
| Correct answers | 3/3 in every run | 0/3 → 2/3 → 3/3 as the implementation was fixed |
| Model calls (3 prompts) | 8 | 23 (2.9×) |
| Tokens | ≈ 6.5 k | ≈ 19.5 k (3.0×) |
| Latency (3 prompts) | 36 s | 108 s (3.0×) |
| Complexity | 1 agent, 1 prompt | 3 prompts, routing schema, state, step limit, report passing, 2 bug classes found |
| Control / auditability | tool calls only | explicit per-step routing log with reasons |
| Failure modes seen | none on these prompts | provider error on forced tool calls, routing loop, supervisor ignoring its rules |

Conclusion for this task: with 3 tools and short questions, one agent was cheaper, faster and at least as accurate.
A supervisor becomes worth its 3× cost when there are many tools or domains (a single prompt and tool list would grow
too large), when steps must be audited or separately permissioned, or when workers need different models or
credentials. Even then, it needs the guard rails that this phase showed to be necessary: schema-constrained routing,
a decision limit, and reports delivered in a form the supervisor actually acts on.
