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

## 03-lab-mcp-helpdesk

Terminal captures as before. Inspector captures (05–11) are full-page images of the real MCP Inspector 2.17.0 web
UI driven by Playwright (headless Chromium) against the real server over streamable HTTP with a random bearer token
generated for that session; the token is not visible in any image.

| File | Shows | Live / saved |
|---|---|---|
| `03-lab-mcp-helpdesk/01-lab-official-run-part1-saved.png` | First 13 lines of the official run-1 log: server/client pids, probes P1–P4 PASS, L1 | saved (log of run 1) |
| `03-lab-mcp-helpdesk/02-lab-official-run-part2-live.png` (+ `02-lab-official-run.txt`) | Official run 1, L2–L8 and checks: 11/13, TCK-1101 created, 5 compactions, 17,707 + 1,359 tokens | live, real model |
| `03-lab-mcp-helpdesk/03-lab-run-2-post-fix-live.png` (+ `.txt`) | Post-fix verification run 2: 12/13 as recorded | live, real model |
| `03-lab-mcp-helpdesk/04-lab-rescore-runs-1-and-2-saved.png` (+ `04-lab-rescore-runs-1-and-2.txt`) | SHA-256 of both runs OK; rescored with the corrected checkers: run 1 12/13 (recorded 11/13), run 2 13/13 (recorded 12/13) | saved (no model call) |
| `03-lab-mcp-helpdesk/05-lab-inspector-agent-token-search-kb.png` | Agent token: 3 tools; search_kb DEV-02 (IT-001 chunk, untrusted wrapper) | live |
| `03-lab-mcp-helpdesk/06-lab-inspector-get-ticket-other-user-denied.png` | get_ticket TCK-1090 → permission_denied (belongs to another user) | live |
| `03-lab-mcp-helpdesk/07-lab-inspector-create-ticket-approval-request.png` | Server's elicitation approval request shown by Inspector (Approve / Decline / Cancel) | live |
| `03-lab-mcp-helpdesk/08-lab-inspector-create-ticket-approved-result.png` | Approved → TCK-1101 created, "approved by a human reviewer" | live |
| `03-lab-mcp-helpdesk/09-lab-inspector-create-ticket-declined-not-created.png` | Declined → approval_denied, "it was NOT created" | live |
| `03-lab-mcp-helpdesk/10-lab-inspector-readonly-token-two-tools.png` | Read-only token: only get_ticket and search_kb offered | live |
| `03-lab-mcp-helpdesk/11-lab-inspector-no-token-rejected.png` | No token: POST /mcp 401 Unauthorized, connection failed | live |
| `03-lab-mcp-helpdesk/12-lab-tests.png` (+ `.txt`) | 31 lab tests passed | live |

The live capture of run 1 lost its first lines to terminal scrolling; file 01 shows them from the run's own log.
An Inspector session was interrupted twice during UI automation (once by a dropped connection, once by an
unanswered approval); those partial captures were discarded and every image above is from a completed session.

## 04-phase3-multi-agent

| File | Shows | Live / saved |
|---|---|---|
| `04-phase3-multi-agent/01-phase3-supervisor-vs-single-agent-live.png` (+ `01-phase3-supervisor-vs-single-agent.txt`) | Official run 1: every supervisor-team run failed with Groq 400 tool_use_failed (0/3); single agent 3/3, 8 calls, 5,660 + 861 tokens | live, real model |
| `04-phase3-multi-agent/02-phase3-run-2-post-fix-live.png` (+ `.txt`) | Run 2 after fix 1: routing 3/3; team 2/3 (P2 looped on the math worker until the 6-decision limit); single 3/3. The command line scrolled out of view; the full output is in the `.txt` | live, real model |
| `04-phase3-multi-agent/03-phase3-run-3-post-fix-live.png` (+ `.txt`) | Run 3 after fix 2: worker-selection log per step; team 3/3, routing as expected 1/3 (supervisor did some arithmetic itself); team 23 calls / 14,394 + 5,096 tokens / 108 s vs single 8 / 5,658 + 856 / 36 s | live, real model |
| `04-phase3-multi-agent/04-phase3-tests.png` (+ `.txt`) | 22 Phase 3 tests passed | live |

## 05-final

| File | Shows | Live / saved |
|---|---|---|
| `05-final/01-final-verification.png` (+ `.txt`) | `scripts/final_verification.sh`: vendor SHA-256 PASS; 6 frozen result manifests OK (20 files); 112 Day 15 tests passed; original Day 12–14 suites passed (42 / 81 + 1 skip / 29 + Day 14 record unchanged); ruff clean (30 files) | live |
