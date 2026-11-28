#!/usr/bin/env bash
# Reproducible environment setup for the Day 15 project (run from anywhere).
#   1. Python 3.12 uv virtual environment in .venv
#   2. exact locked dependencies from requirements.txt
#   3. a .pth file so the copied Day 12-14 packages (src, rag_v2, lab_it_helpdesk) import unchanged
#      for servers and scripts started outside pytest (MCP Inspector, Claude Code, CLI runs)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
uv pip sync requirements.txt --python .venv/bin/python
SITE=$(.venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
printf '%s\n' "$ROOT/vendor/rag" "$ROOT/vendor/helpdesk" "$ROOT" > "$SITE/day15-vendor-paths.pth"
echo "wrote $SITE/day15-vendor-paths.pth"
.venv/bin/python -c "import src.retrieval, rag_v2.hybrid, lab_it_helpdesk.executor; print('vendor imports OK')"
