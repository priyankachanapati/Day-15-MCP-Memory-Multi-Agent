# Day 15 – Evidence Index

Capture method: Claude opens a dedicated Terminal tab, types the command visibly, waits for it to finish and captures
**only that Terminal window** (`screencapture -x -o -l <window id>`). Terminal is full-screen, so the window shows a tab
bar; the top 80 px (tab bar) are cropped off and the image is cropped to the text area. No pixel is edited.
Each terminal screenshot has a `.txt` companion written by `tee` during the same run.

**Live** = the command ran at capture time. **Saved** = a stored result is displayed without rerunning.

## 00-setup

| File | Shows | Live / saved |
|---|---|---|
| `00-setup/01-setup-environment-versions.png` (+ `.txt`) | Python 3.12.16; mcp 1.30.0, chromadb 1.5.9, groq 1.7.0, langgraph 1.2.24, langchain-core 1.8.5, langchain-groq 1.2.1, pydantic 2.14.4, rank-bm25 0.2.2, tiktoken 0.14.0, pytest 9.2.0, ruff 0.17.6; no torch / sentence-transformers; 118 locked packages | live |
| `00-setup/02-setup-vendor-sha256-verification.png` (+ `.txt`) | `scripts/verify_vendor.sh`: Day 12 (25), Day 13 (20), Day 14 (26) files PASS vs copy, original commit and original files; 71 files, none unlisted | live |
| `00-setup/03-setup-day15-tests-and-ruff.png` (+ `.txt`) | `pytest -v tests/setup`: 22 passed; `ruff check .`: All checks passed | live |
| `00-setup/04-setup-copied-day12-14-test-suites.png` (+ `.txt`) | Original Day 12–14 tests in the Day 15 env: 42 passed / 2 deselected; 81 passed / 1 skipped; 29 passed / 1 deselected; Day 14 official run record 12 files unchanged | live |
| `00-setup/05-setup-github-private-repository.png` (+ `.txt`) | Setup commit `df21cf6`; `main...origin/main`; local HEAD = remote HEAD; repo visibility PRIVATE; 95 files on GitHub `main` | live |

## 01-phase1-mcp

Browser screenshots (01–05) are full-page captures of the real MCP Inspector 2.17.0 web UI, driven by Playwright
(headless Chromium) against the real stdio server; no browser-control tool was available in the session. The
Inspector's local API token is not visible in any image.

| File | Shows | Live / saved |
|---|---|---|
| `01-phase1-mcp/01-phase1-inspector-connected-stdio.png` | Inspector connected to `policy-docs` over STDIO, protocol MCP 2025-11-25; tools/list, resources/list OK in the protocol log | live |
| `01-phase1-mcp/02-phase1-inspector-search-docs-result.png` | `search_docs` (READ-ONLY, IDEMPOTENT) with DEV-01; 4 HR-001/HR-002 chunks with similarities 0.47–0.40 | live |
| `01-phase1-mcp/03-phase1-inspector-get-policy-result.png` | `get_policy` IT-001 returns the full Password and Account Security Policy | live |
| `01-phase1-mcp/04-phase1-inspector-get-policy-invalid-id.png` | `get_policy` HR-999: server-side validation error "unknown policy_id" (Run #2 ERROR) | live |
| `01-phase1-mcp/05-phase1-inspector-resource-policies.png` | Resource `docs://policies` (policy-catalogue, application/json) read via resources/read | live |
| `01-phase1-mcp/06-phase1-inspector-cli-tools-list-and-call.png` (+ `.txt`) | Inspector CLI: tools/list (2 read-only tools) and tools/call search_docs (DEV-04): 3 relevant HR-002 chunks | live |
| `01-phase1-mcp/07-phase1-claude-code-mcp-tool-call.png` (+ `.txt`) | Claude Code 2.1.332 with project `.mcp.json`: server `connected`, tool call `mcp__policy-docs__search_docs`, cited answer (HR-002 §6), matching server-side call log entry | live |

## 02-phase2-memory

Real-model runs (Groq openai/gpt-oss-120b, temperature 0) are official runs; their result files are hashed in
`results/phase2/official-runs.sha256`. The key was read in place from the Day 14 `.env` via `DAY15_ENV_FILE`.

| File | Shows | Live / saved |
|---|---|---|
| `02-phase2-memory/01-phase2-context-budget.png` (+ `.txt`) | Context budget per call: 263 + 703 + 919 + 113 + 162 + 3,000 + 1,024 = 6,184 tokens (4.7 % of 131,072, from the Groq models API); verification call estimated 1,936 vs API 1,794 prompt tokens (−7.9 %) | live, real model |
| `02-phase2-memory/02-phase2-long-term-session-a-save.png` (+ `.txt`) | Session A, process 83015: agent calls save_memory twice (ThinkPad X1 Carbon; email over phone) | live, real model |
| `02-phase2-memory/03-phase2-long-term-session-b-recall-new-process.png` (+ `.txt`) | Session B, new process 83079, empty short-term memory: both facts recalled (similarity 0.25, 0.21) and answered | live, real model |
| `02-phase2-memory/04-phase2-short-term-summarisation-compaction.png` (+ `.txt`) | 5 turns, last 2 kept: 3 compactions with token counts and running summaries; VPN status answered from the summary; TCK-1077 warning lost in the 3rd summary (finding, fixed after the run) | live, real model |
| `02-phase2-memory/05-phase2-memory-tests.png` (+ `.txt`) | 22 Phase 2 tests passed (incl. cross-process persistence, user isolation, secret refusal, 2 regression tests) | live |

An earlier, identical budget run printed a wrong explanation line (it said the API counts more tokens, while the
measured difference was −142); the wording was fixed and the run above (same numbers) is the official one.
