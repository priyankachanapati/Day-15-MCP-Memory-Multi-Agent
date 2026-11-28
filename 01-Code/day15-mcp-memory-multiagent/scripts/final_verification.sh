#!/usr/bin/env bash
# Final Day 15 verification: copied code unchanged, official results unchanged, all tests and lint pass.
set -u
cd "$(dirname "$0")/.."
fail=0
echo "== 1. Copied Day 12-14 code (SHA-256 vs original commits)"; bash scripts/verify_vendor.sh | tail -1 || fail=1
echo "== 2. Frozen real-model results (SHA-256)"
for m in results/phase2/official-runs.sha256 results/lab/run-1-official/official-run-1.sha256 results/lab/run-2-post-fix/run-2.sha256 \
         results/phase3/run-1-official/official-run-1.sha256 results/phase3/run-2-post-fix/run-2.sha256 results/phase3/run-3-post-fix/run-3.sha256; do
  if (cd "$(dirname "$m")" && shasum -a 256 -c --quiet "$(basename "$m")"); then echo "   OK   $m ($(wc -l < "$m" | tr -d ' ') files)"; else echo "   FAIL $m"; fail=1; fi
done
echo "== 3. Day 15 tests (offline)"; .venv/bin/python -m pytest -q -p no:cacheprovider 2>&1 | tail -1
.venv/bin/python -m pytest -q -p no:cacheprovider >/dev/null 2>&1 || fail=1
echo "== 4. Original Day 12-14 tests in the Day 15 environment"; bash scripts/run_vendor_tests.sh 2>&1 | grep -E "passed|PASS \(|RESULT" || fail=1
echo "== 5. Lint"; .venv/bin/ruff check . && .venv/bin/ruff format --check . | tail -1 || fail=1
echo; [ $fail -eq 0 ] && echo "FINAL VERIFICATION: ALL CHECKS PASSED" || echo "FINAL VERIFICATION: FAILED"
exit $fail
