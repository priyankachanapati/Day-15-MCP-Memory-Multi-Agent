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
