#!/usr/bin/env bash
# Re-run the ORIGINAL Day 12-14 test files (copied verbatim into vendor/) inside the Day 15 environment.
# Proves the reused code still behaves as it did on its own day with the Day 15 dependency set.
# Offline: real-API tests (Day 12 `integration`) are deselected. Exit code 0 only if every suite passes.
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python
fail=0
run() { echo "== $1"; shift; $PY -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -2; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1; echo; }
run "Day 12 RAG v1 tests (vendor/rag/tests)"            vendor/rag/tests
run "Day 13 RAG v2 tests, copied subset (vendor/rag/tests_v2)" vendor/rag/tests_v2
# test_official_run_record_is_unchanged hashes Day 14's official-run files INCLUDING the Day 14 evidence log
# ../../03-Evidence/01-lab-scenario-run-output.txt, which lives outside the Day 14 project and is not copied here.
# It is deselected in the copy and the same check is run below, read-only, on the original Day 14 project instead.
run "Day 14 helpdesk lab tests (vendor/helpdesk/tests/lab)"   vendor/helpdesk/tests/lab \
    --deselect vendor/helpdesk/tests/lab/test_scenario_checkers.py::test_official_run_record_is_unchanged
D14="../../../Day-14/01-Code/day14-agent-development"
echo "== Day 14 official run 1 record (original project, read-only: shasum -c results/lab/official-run-1.sha256)"
if [ -d "$D14" ]; then
  if (cd "$D14" && shasum -a 256 -c --quiet results/lab/official-run-1.sha256); then
    echo "PASS ($(wc -l < "$D14/results/lab/official-run-1.sha256" | tr -d ' ') files unchanged)"
  else echo "FAIL"; fail=1; fi
else echo "original Day 14 project not found - skipped"; fi
echo
[ $fail -eq 0 ] && echo "RESULT: ALL COPIED TEST SUITES PASSED" || echo "RESULT: A COPIED TEST SUITE FAILED"
exit $fail
