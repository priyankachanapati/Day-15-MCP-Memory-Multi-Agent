#!/usr/bin/env bash
# Phase 1: Claude Code as the MCP client of the policy-docs server (project-scoped .mcp.json, stdio transport).
# Runs one non-interactive Claude Code turn and prints, from Claude Code's own event stream:
#   the MCP server connection status, every tool call Claude made, and the final answer;
# then the server-side record of the same call (results/phase1/docs-server-calls.jsonl).
# Usage: bash scripts/claude_code_mcp_demo.sh "question"
set -euo pipefail
cd "$(dirname "$0")/.."
Q=${1:-"What is the IT Service Desk's internal extension number?"}
OUT=$(mktemp)
before=$(wc -l < results/phase1/docs-server-calls.jsonl 2>/dev/null || echo 0)
claude -p "Answer using the policy-docs MCP server (call search_docs) and cite the policy id: $Q" \
  --mcp-config .mcp.json --strict-mcp-config --allowedTools "mcp__policy-docs__search_docs" \
  --output-format stream-json --verbose > "$OUT"
echo "== Claude Code $(claude --version | cut -d' ' -f1) | MCP servers at session start:"
jq -c 'select(.type=="system" and .subtype=="init") | .mcp_servers[]' "$OUT"
echo "== Tool calls made by Claude Code:"
jq -c 'select(.type=="assistant") | .message.content[] | select(.type=="tool_use") | {tool: .name, input}' "$OUT"
echo "== Final answer:"
jq -r 'select(.type=="result") | .result' "$OUT"
echo "== Server-side call log (new entries in results/phase1/docs-server-calls.jsonl):"
tail -n +"$((before + 1))" results/phase1/docs-server-calls.jsonl
rm -f "$OUT"
