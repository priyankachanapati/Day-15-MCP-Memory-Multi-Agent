# Phase 2 – Memory and context management

## Context window vs model weights

| | Model weights | Context window |
|---|---|---|
| What it is | The billions of numbers learned in training (gpt-oss-120b) | The tokens sent in one request: system prompt, tool schemas, history, retrieved text, plus the reply |
| When it changes | Only by training / fine-tuning | On every call, by the application |
| What it holds | General language and world knowledge, frozen at the training cut-off | Everything the model can use *right now*: the user's facts, the conversation, tool results |
| Persistence | Permanent, shared by all users | Gone after the call: the API is stateless, so "memory" means the app re-sends what matters |
| Limit | Fixed size | 131,072 tokens for openai/gpt-oss-120b (Groq models API) |

So an agent does not "learn" from a conversation. Short-term memory is the part of the conversation the app chooses to
re-send. Long-term memory is information the app stores outside the model (ChromaDB here) and injects back when relevant.

## Context budget (results/phase2/context-budget.json)

| Component | Tokens | Note |
|---|---|---|
| System prompt (rules + memory rules) | 263 | every call |
| Tool schemas (5 tools) | 703 | every call |
| Retrieved chunks (search_kb, Day 13 hybrid, 4 chunks, DEV-04) | 919 | measured |
| Long-term memories (k = 3) | 113 | injected into the system prompt |
| Running summary | 162 | 120-word limit |
| Conversation history (last 4 turns) | 3,000 | limit enforced by compaction |
| Output reserve | 1,024 | max_completion_tokens |
| **Total per call** | **6,184** | **4.7 % of 131,072; 124,888 headroom** |

Verification: one real request with the same system prompt, tools and retrieved chunks was estimated at 1,936 prompt
tokens; the API reported 1,794 (−7.9 %), so the tiktoken estimate is conservative. The budget is small compared with
the window, but every token is re-sent and billed on every call of every turn, and long histories slow the model down
and dilute attention; that is why history is capped and compacted rather than left to grow.

## Memory design

- **Short-term** (`short_term.py`): last N turns verbatim + running summary. After each turn, if more than N turns are
  held or the history exceeds the token cap, the oldest whole turns are folded into the summary by an LLM summarizer
  (previous summary + transcript of the folded turns → new summary). Whole turns are folded so a tool call is never
  separated from its result.
- **Long-term** (`long_term.py`): ChromaDB collection `agent_memory`, Day 12 MiniLM embeddings, cosine similarity,
  per-user filter, de-duplication by hash, refusal of secret-like facts, recall threshold 0.15 (calibrated:
  `results/phase2/recall-calibration.json`). The model saves facts with a `save_memory` tool; before every turn the
  top 3 memories are recalled and injected into the system prompt as data.
- **Agent** (`memory_agent.py`): the Day 14 helpdesk agent (model client, guarded executor, approval, false-success
  guard) with both memories, behind a ToolBackend interface so the main lab can swap the local tools for MCP tools.

## Official runs (real model, 2026-11-28; hashes in results/phase2/official-runs.sha256)

| Run | Result |
|---|---|
| Long-term, session A (process 83015) | 2 facts saved with save_memory (ThinkPad X1 Carbon; email over phone); 3 calls, 2,615 + 173 tokens |
| Long-term, session B (new process 83079, empty short-term memory) | Both facts recalled (similarity 0.25 and 0.21) and answered correctly; 1 call, 896 + 89 tokens |
| Short-term, 5 turns, last 2 kept | 3 compactions (history 465→294, 389→137, 294→252 tokens); VPN status correctly answered from the summary in turn 5; agent 7 calls 6,336 + 816 tokens, summarizer 3 calls 1,152 + 512 tokens |

Findings, reported as observed:
1. **Lossy summary.** Summary 2 recorded that TCK-1077 contained a suspicious request; summary 3 dropped it, and in
   turn 5 the agent said there was "nothing unusual" about TCK-1077 (wrong). Causes: the transcript given to the
   summarizer truncated tool output at 400 characters (the injected text was cut off) and the prompt did not require
   security notes to be kept. **Fixed after the run** (transcript limit 1,200 characters; prompt rule "security notes
   are never dropped"), covered by 2 regression tests; the official run is unchanged.
2. **Hallucinated policy.** In turn 4 the agent invented an accidental-damage policy: this local agent has no knowledge
   base tool. The main lab adds `search_kb` (Day 13 hybrid RAG) for policy questions.
3. **Small embedding model.** Recall similarities are low for paraphrases (0.12–0.25), so the threshold had to be
   calibrated (0.15); "What team am I in?" (0.116) falls below it in the calibration set.
