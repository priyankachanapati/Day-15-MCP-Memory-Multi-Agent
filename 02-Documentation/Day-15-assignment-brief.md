# Day 15 — AI07: MCP, Memory & Multi-Agent Systems

**Date assigned:** 2026-11-28
**Due date:** not stated in the assignment text provided
**Status:** Completed - Pending Review (not submitted)

> Status definitions: see `MASTER_INSTRUCTIONS.md` §7. Use **Submitted** only after the user confirms actual submission.
> The user confirmed that the AI07 assignment (not the earlier FS07 one) is the one to follow.

## 1. Assignment Brief (requirements as provided by the user, unchanged)

PHASE 1 – MCP:
- Learn MCP architecture.
- Use Python MCP SDK (FastMCP).
- Build search_docs(query) wrapping the Day 12 retriever.
- Extend to 2 tools and 1 resource.
- Test using MCP Inspector.
- Connect to Claude Desktop or Claude Code.

PHASE 2 – Agent Memory:
- Explain context window vs model weights.
- Calculate context budget: system prompt, tool schemas, retrieved chunks and conversation history.
- Implement short-term memory using last N turns and running summary.
- Implement long-term memory using ChromaDB and similarity retrieval.
- Integrate memory into the Day 14 agent.
- Test summarisation and memory retention.

PHASE 3 – Multi-Agent:
- Understand supervisor, swarm/handoffs and hierarchical architectures.
- Implement LangGraph supervisor with researcher and math specialist agents.
- Test 3 prompts and log worker selection.
- Document single-agent vs multi-agent trade-offs.

MAIN LAB:
Convert helpdesk tools into an MCP server:
- search_kb (reuse Day 13 RAG)
- get_ticket
- create_ticket (approval required)
- Connect Day 14 agent as MCP client.
- Implement conversation compaction.
- Add input validation, server authentication and least-privilege permissions.
- Capture MCP Inspector screenshots and memory tests.

## 2. Learning Objectives (derived from the phases; no separate objective list was provided)

- LO1 Explain the MCP architecture (host, client, server; tools, resources; transports) and build a server with FastMCP.
- LO2 Expose existing retrieval (Day 12 / Day 13) as MCP tools and resources; test with MCP Inspector and a real client.
- LO3 Explain context window vs model weights and calculate a context budget.
- LO4 Implement short-term (last N turns + running summary) and long-term (ChromaDB similarity) agent memory.
- LO5 Explain supervisor, swarm/handoff and hierarchical multi-agent architectures; implement a LangGraph supervisor.
- LO6 Secure an MCP server: input validation, authentication, least privilege, human approval for writes.

## 3. Requirements & Constraints

- Python 3.12 (uv venv), official MCP Python SDK with FastMCP (`mcp` 1.30.0 – see §6), LangGraph, ChromaDB, Groq
  `openai/gpt-oss-120b` at temperature 0.
- Days 12–14 are never modified; reused code is copied verbatim and verified with SHA-256 manifests.
- Unit tests use mocks/scripted models; real API calls kept to the minimum needed for evidence.
- Secrets never appear in logs, screenshots or commits. Auth, authorization, validation and approval are enforced in
  server code. `create_ticket` can never run without explicit approval; a read-only token can never invoke a write tool.
- Memory persistence must be tested across separate processes.

## 4. Evaluation Criteria

No rubric criteria, weights or pass mark were included in the assignment text provided. Per the user's decision (D5),
none are invented: every deliverable is mapped requirement-by-requirement (§5) and to these requirements in the
Google Doc's evidence-mapping tables.

## 5. Task Checklist

Setup
- [x] Day-15 folder structure, project `01-Code/day15-mcp-memory-multiagent/`
- [x] uv venv Python 3.12, `requirements.in` → locked `requirements.txt` (constraints = Day 13/14 environments)
- [x] Day 12/13/14 code copied verbatim + SHA-256 manifests + `scripts/verify_vendor.sh` (all PASS)
- [x] Original Day 12–14 tests re-run in the Day 15 env (`scripts/run_vendor_tests.sh`, all PASS)
- [x] Setup tests (22) + ruff clean; evidence 01–04 captured
- [x] Groq key read in place from the Day 14 `.env` via `DAY15_ENV_FILE` (never copied); OK/FAIL check: OK. MCP tokens generated per run
- [x] Private repo `Day-15-MCP-Memory-Multi-Agent` created, Setup committed and pushed (`df21cf6`)
- [x] Google Doc created with the Setup section (Drive: "Day 15 – AI07 MCP, Memory & Multi-Agent Systems – Project Documentation", 5 figures)

Phase 1 – MCP
- [x] MCP architecture notes · [x] FastMCP server: `search_docs(query)` (Day 12 retriever) · [x] 2nd tool + 1 resource
- [x] Tests (in-memory client) · [x] MCP Inspector evidence · [x] Claude Code via project `.mcp.json` evidence

Phase 2 – Memory
- [x] Context window vs weights note · [x] Context budget (system prompt, tool schemas, chunks, history)
- [x] Short-term memory (last N + running summary) · [x] Long-term memory (ChromaDB similarity)
- [x] Integrated into the Day 14 agent · [x] Tests: summarisation, retention, cross-process persistence

Main lab – MCP helpdesk
- [x] Server: `search_kb` (Day 13 hybrid), `get_ticket`, `create_ticket` (approval required)
- [x] Input validation, bearer-token authentication, least-privilege scopes
- [x] Day 14 agent as MCP client · [x] Conversation compaction
- [x] Tests incl. read-only token cannot call `create_ticket`; no write without approval
- [x] MCP Inspector screenshots + memory test evidence

Phase 3 – Multi-agent
- [x] Architecture notes (supervisor, swarm/handoffs, hierarchical) · [x] LangGraph supervisor + researcher + math
- [x] 3 prompts with worker-selection log · [x] Single- vs multi-agent trade-offs (measured)

Closing
- [x] Knowledge-check prep · [x] Learning-objective mapping · [x] Conclusion · [x] `DAILY_PROGRESS.md` · [x] Final verification

## 6. Dependencies & Missing Information

| Item | Type | Resolution |
|------|------|------------|
| Rubric weights / pass mark | Missing info | RESOLVED: none provided; not invented (D5) |
| `.env` (Groq key, MCP tokens) for Day 15 | Dependency | RESOLVED: key read in place from the Day 14 `.env` (DAY15_ENV_FILE); MCP tokens generated per run |
| `mcp` 2.x renamed FastMCP → MCPServer | Dependency | RESOLVED: pinned `mcp<2` (1.30.0) to use FastMCP as the brief states |
| Reranker for `search_kb` | Decision | RESOLVED (D3): hybrid BM25 + RRF, no reranker, no torch |
| MCP client | Decision | RESOLVED (D4): Claude Code, project-scoped `.mcp.json`; Claude Desktop config untouched |
| Execution order | Decision | RESOLVED (D2): Setup → Phase 1 → Phase 2 → Main lab → Phase 3 → Closing |
| Screenshots / Google Doc | Decision | RESOLVED (D6 update): Claude captures (window-only `screencapture`) and builds the doc progressively |

## 7. Deliverables

| Deliverable | Location | Status |
|-------------|----------|--------|
| Setup | `Day-15/01-Code/day15-mcp-memory-multiagent/` (`vendor/`, `scripts/`, `tests/setup/`) | Completed - Pending Review |
| Phase 1 | `.../phase1_mcp/` | Completed - Pending Review |
| Phase 2 | `.../phase2_memory/` | Completed - Pending Review |
| Main lab | `.../lab_mcp_helpdesk/` | Completed - Pending Review |
| Phase 3 | `.../phase3_multiagent/` | Completed - Pending Review |
| Evidence | `Day-15/03-Evidence/` (phase folders, `evidence-index.md`) | Completed - Pending Review |
| Google Doc | https://docs.google.com/document/d/13oyXcc3VMQYSYhScQ3uk7EPUkKYUybHK8RJLOklQJQk/edit (complete: 11 sections, 38 embedded figures; the earlier Setup-only doc 1xOkLOeMpYu-… is superseded) | Completed - Pending Review |
