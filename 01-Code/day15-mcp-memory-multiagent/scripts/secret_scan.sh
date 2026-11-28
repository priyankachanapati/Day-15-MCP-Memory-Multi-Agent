#!/usr/bin/env bash
# Scan the STAGED files of the Day 15 repository for key-like strings and forbidden files. Exit 1 on any finding.
set -u
cd "$(git rev-parse --show-toplevel)"
pat='(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|MCP_INSPECTOR_API_TOKEN=[0-9a-f]{16,}|Bearer [A-Za-z0-9_-]{20,})'
# Exact fake values used on purpose to test that the server rejects unknown tokens (not secrets):
allow='Bearer forged-token-0123456789|Bearer not-a-real-token-123456'
hits=$(git diff --cached --name-only -z | xargs -0 grep -noIE "$pat" 2>/dev/null | grep -vE ":($allow)$" | wc -l | tr -d ' ')
bad=$(git diff --cached --name-only | grep -E '(^|/)\.env$|/\.venv/|__pycache__|/\.chroma|settings\.local\.json' | wc -l | tr -d ' ')
echo "staged files: $(git diff --cached --name-only | wc -l | tr -d ' ') | key-like strings: $hits | forbidden files: $bad"
[ "$hits" = 0 ] && [ "$bad" = 0 ]
