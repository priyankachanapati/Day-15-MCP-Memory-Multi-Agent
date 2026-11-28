# Phase 1 – MCP architecture and the policy-docs server

## MCP in one paragraph

The Model Context Protocol (MCP) is an open JSON-RPC 2.0 protocol that lets an AI application use external
capabilities through one standard interface instead of one custom integration per tool. Three roles take part:

| Role | What it is | In Day 15 |
|---|---|---|
| Host | The AI application the user works in; it owns the model and decides what to send it | Claude Code; the Day 14 agent (main lab) |
| Client | A connector inside the host, one per server; it speaks MCP to exactly one server | Claude Code's built-in client; `mcp.ClientSession` in the lab agent |
| Server | A program that exposes capabilities | `phase1_mcp/docs_server.py` (policy-docs); `lab_mcp_helpdesk/server.py` (it-helpdesk) |

## What a server exposes

| Primitive | Controlled by | Purpose | policy-docs |
|---|---|---|---|
| Tools | the model (it decides to call them) | actions or queries with a JSON-Schema input | `search_docs(query, top_k)`, `get_policy(policy_id)` |
| Resources | the application/user (read, attach as context) | read-only data addressed by a URI | `docs://policies` (JSON catalogue) |
| Prompts | the user (templates) | reusable prompt templates | not used |

A session starts with `initialize` (protocol version and capabilities are negotiated), then the client discovers the
capabilities (`tools/list`, `resources/list`) and uses them (`tools/call`, `resources/read`). Tool annotations
(`readOnlyHint`, `destructiveHint`, `idempotentHint`) tell the client how risky a tool is. Servers can also send
requests to the client, for example **elicitation** (ask the user to confirm or fill in a form). The main lab uses
elicitation for human approval of `create_ticket`.

## Transports

| Transport | How | When | Authentication |
|---|---|---|---|
| stdio | The client starts the server as a child process; messages are newline-delimited JSON on stdin/stdout | Local tools (Claude Code, MCP Inspector) | Process-level: credentials come from the environment the client sets |
| Streamable HTTP | One HTTP endpoint (`/mcp`); POST for requests, optional SSE stream for server messages | Remote/shared servers | HTTP `Authorization: Bearer <token>` checked on every request (main lab) |

stdout is reserved for protocol messages on stdio, so the docs server logs to stderr and to
`results/phase1/docs-server-calls.jsonl`.

## The policy-docs server

`phase1_mcp/docs_core.py` wraps the Day 12 RAG v1 retriever without changing it: `RAGPipeline` (vendor copy,
byte-identical to Day 12 commit b366fc8) builds the local all-MiniLM-L6-v2 embedder, the ChromaDB store (cosine) and
`Retriever` (top-k, relevance threshold 0.25). Day 15 uses its own index directory (`.chroma-phase1/`), built from the
same 6-policy corpus on first use. `phase1_mcp/docs_server.py` is a FastMCP server: the tool signatures and
`pydantic.Field` constraints become the JSON Schemas that clients see (`query` 1–500 characters, `top_k` 1–8,
`policy_id` pattern), and `docs_core` validates again on the server side (unknown policy ids, empty queries).

Clients used:
- **MCP Inspector 2.17.0** (web UI and CLI) over stdio: connection, tool listing, `search_docs`, `get_policy`, an
  invalid id and the `docs://policies` resource (evidence 01–06).
- **Claude Code 2.1.332** with the project-scoped `.mcp.json` (evidence 07). The run passes the same file with
  `--mcp-config .mcp.json --strict-mcp-config`, an explicit way to load project servers for a non-interactive run
  (an interactive `claude` session asks the user to approve servers from a project `.mcp.json` first).
