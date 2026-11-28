# Day 15 – AI07 MCP, Memory & Multi-Agent Systems

Python 3.12 · official MCP Python SDK 1.30.0 (`mcp.server.fastmcp.FastMCP`) · ChromaDB 1.5.9 · LangGraph 1.2.24 ·
Groq `openai/gpt-oss-120b` (temperature 0) · pytest · ruff.

| Deliverable | Folder | Status |
|---|---|---|
| Setup – environment, reused Day 12–14 code, verification | [`vendor/`](vendor/), [`scripts/`](scripts/), tests [`tests/setup/`](tests/setup/) | Completed – Pending Review |
| Phase 1 – MCP server (`search_docs`, `get_policy`, `docs://policies`) | [`phase1_mcp/`](phase1_mcp/), [`.mcp.json`](.mcp.json), tests [`tests/phase1/`](tests/phase1/) | Completed – Pending Review |
| Phase 2 – Agent memory (budget, short-term + summary, long-term ChromaDB) | [`phase2_memory/`](phase2_memory/), tests [`tests/phase2/`](tests/phase2/), results [`results/phase2/`](results/phase2/) | Completed – Pending Review |
| Main lab – authenticated MCP helpdesk server + Day 14 agent as MCP client | [`lab_mcp_helpdesk/`](lab_mcp_helpdesk/), tests [`tests/lab/`](tests/lab/), results [`results/lab/`](results/lab/) | Completed – Pending Review |
| Phase 3 – LangGraph supervisor (researcher + math) vs single agent | [`phase3_multiagent/`](phase3_multiagent/), tests [`tests/phase3/`](tests/phase3/), results [`results/phase3/`](results/phase3/) | Completed – Pending Review |

Design notes and results: `../../02-Documentation/` (phase1-mcp-architecture.md, phase2-memory-and-context.md,
lab-mcp-helpdesk.md, phase3-multi-agent.md, knowledge-check-preparation.md, diagrams/).

## Setup

```bash
bash scripts/setup_env.sh        # uv venv (Python 3.12) + exact lock + vendor import paths
cp .env.example .env             # add your own GROQ_API_KEY and random MCP tokens (never commit .env)
bash scripts/verify_vendor.sh    # copied Day 12-14 files == original commits (SHA-256)
.venv/bin/python -m pytest       # Day 15 tests (offline, no API calls)
bash scripts/run_vendor_tests.sh # the ORIGINAL Day 12-14 tests, re-run in the Day 15 environment
```

Dependencies: [`requirements.in`](requirements.in) (direct) → [`requirements.txt`](requirements.txt) (118 locked packages),
compiled with `uv pip compile requirements.in -c constraints/day13-day14-environments.txt -o requirements.txt`. The
constraints file holds the exact Day 13 lock and Day 14 environment, so every shared package keeps its earlier version
(only `httpx` differed between Day 13 and Day 14; it resolves to 0.29.0, Day 14's version).

- `mcp<2`: the brief asks for FastMCP. In `mcp` 2.x FastMCP was renamed `MCPServer`, so the 1.x line (1.30.0) is used.
- No reranker: `search_kb` uses Day 13 hybrid retrieval (BM25 + RRF) without the cross-encoder, so torch and
  sentence-transformers are not installed.

## Reused code (copied verbatim, never edited)

| Origin (pushed commit) | Copied to | Files | Manifest |
|---|---|---|---|
| Day 12 `day12-policy-qa-rag` @ `b366fc8` – RAG v1 (`src/`, 6-policy corpus, tests) | `vendor/rag/` | 25 | [`vendor/day12-b366fc8.sha256`](vendor/day12-b366fc8.sha256) |
| Day 13 `Day-13-Evaluated-RAG-Assistant` @ `7862f39` – RAG v2 `rag_v2/` (all but `chunk_analysis.py`) + 5 test files | `vendor/rag/` | 20 | [`vendor/day13-7862f39.sha256`](vendor/day13-7862f39.sha256) |
| Day 14 `Day-14-Agent-Development` @ `ef4f1fa` – `lab_it_helpdesk/`, `tests/lab/`, official run 1 records | `vendor/helpdesk/` | 26 | [`vendor/day14-ef4f1fa.sha256`](vendor/day14-ef4f1fa.sha256) |

The manifests were generated from the original repositories' commits (`git show <commit>:<path>`).
`scripts/verify_vendor.sh` checks the copies against the manifests, the manifests against the original commits and the
original working trees, and that `vendor/` holds no unlisted file. `scripts/setup_env.sh` adds `vendor/rag` and
`vendor/helpdesk` to the venv's import path (`.pth` file) so the copied packages (`src`, `rag_v2`, `lab_it_helpdesk`)
import without any edit.

## Commands

```bash
# real-model runs read the Groq key from .env, or from another .env given by DAY15_ENV_FILE (never printed)
.venv/bin/python -m phase1_mcp.docs_server                       # stdio MCP server (Inspector / Claude Code start it)
npx -y @modelcontextprotocol/inspector@2.17.0 --cli --cwd $PWD .venv/bin/python -m phase1_mcp.docs_server --method tools/list
bash scripts/claude_code_mcp_demo.sh "Can I use public Wi-Fi when working from home?"   # Claude Code as MCP client
.venv/bin/python -m phase2_memory.budget --verify                 # context budget (+1 real call)
.venv/bin/python -m phase2_memory.calibrate_recall                # long-term memory recall threshold (local)
.venv/bin/python -m phase2_memory.demo --name NAME [--store DIR] [--max-turns N] "message" ...
HELPDESK_TOKEN_AGENT=... HELPDESK_TOKEN_READONLY=... .venv/bin/python -m lab_mcp_helpdesk.server --port 8765
.venv/bin/python -m lab_mcp_helpdesk.run_scenarios --out NAME     # server + agent scenarios (real model)
.venv/bin/python -m lab_mcp_helpdesk.run_scenarios --rescore results/lab/run-1-official   # re-check saved records
.venv/bin/python -m phase3_multiagent.run_prompts --out NAME      # supervisor team vs single agent (real model)
```

## Results (real model, Groq openai/gpt-oss-120b, temperature 0)

| Deliverable | Result |
|---|---|
| Phase 1 | Inspector web UI + CLI and Claude Code 2.1.332 used the server over stdio (search_docs, get_policy, docs://policies, invalid input rejected) |
| Phase 2 | Budget 6,184 tokens per call (4.7 % of 131,072); fact saved in one process and recalled in a new process; 3 compactions in a 5-turn session (one lossy summary found and fixed) |
| Main lab | Official run 1: 11/13 (one checker false negative, one genuine recall failure after compaction), 0 unapproved writes; rescored 12/13; post-fix run 2: 12/13 recorded, 13/13 rescored |
| Phase 3 | Team 0/3 → 2/3 → 3/3 over three runs as two supervisor bugs were fixed; single agent 3/3 each run with about one third of the calls, tokens and time |

All real-model results are frozen with SHA-256 files next to them (`results/*/…sha256`).

## Tests

`.venv/bin/python -m pytest` – **112 passed (67 test functions)**, offline: setup 22 (9), Phase 1 14 (7), Phase 2 23 (19),
lab 31 (20), Phase 3 22 (12). `bash scripts/run_vendor_tests.sh` re-runs the original Day 12–14 tests (below).

## Tests (Setup)

| Suite | Command | Result |
|---|---|---|
| Day 15 setup checks | `.venv/bin/python -m pytest` | 22 passed (9 test functions, 22 cases) |
| Day 12 tests (copied) | `bash scripts/run_vendor_tests.sh` | 42 passed, 2 deselected (`integration` = real Groq API) |
| Day 13 tests, copied subset (5 files) | same | 81 passed, 1 skipped (cross-encoder test skips itself: no reranker installed, by design) |
| Day 14 lab tests (copied) | same | 29 passed, 1 deselected (see below) |
| ruff | `.venv/bin/ruff check .` | clean (`vendor/` excluded: verbatim copies) |

`test_official_run_record_is_unchanged` hashes Day 14's official-run files including a Day 14 evidence log that sits
outside the Day 14 project (`../../03-Evidence/...`) and is not copied. It is deselected in the copy, and the same check
(`shasum -c results/lab/official-run-1.sha256`) runs read-only on the original Day 14 project instead: 12 files unchanged.
