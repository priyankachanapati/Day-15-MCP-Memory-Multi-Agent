"""Phase 3 official run: 3 prompts (research-only, math-only, mixed) through the LangGraph supervisor team AND the
single-agent baseline, with the real model. Logs worker selection per step and compares calls, tokens and latency.

    DAY15_ENV_FILE=... python -m phase3_multiagent.run_prompts
Outputs: results/phase3/<OUT>/run.json and worker-selection.jsonl (--out, default run-latest)
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

from common.config import LLM_MODEL, RESULTS

from .supervisor import UsageTracker, build_single, build_team, live_models, run_single, run_team

DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−  "), " ")

PROMPTS = [  # (id, kind, prompt, expected workers, required facts as regexes) - facts from HR-001 / HR-003
    (
        "P1",
        "research-only",
        "How far in advance do I have to request a two-week holiday?",  # Day 13 DEV-01
        ["researcher"],
        [r"\b21\b"],
    ),
    (
        "P2",
        "math-only",
        "An employee had 20 days of annual leave and has taken 3.5 days and then 6.25 days. How many days "
        "remain, and what percentage of the allowance has been used?",
        ["math"],
        [r"10\.25", r"48\.75"],
    ),
    (
        "P3",
        "mixed",
        "On a 7-hour business flight can I book premium economy, and what is the most I could claim for meals "
        "on a 4-day business trip?",
        ["researcher", "math"],
        [r"premium economy", r"\b240\b"],
    ),
]


def check(answer: str, facts) -> bool:
    a = (answer or "").translate(DASHES)
    return all(re.search(f, a, re.I) for f in facts)


def main(out_name: str) -> None:
    router, worker = live_models()
    team, single = build_team(router, worker), build_single(worker)
    out_dir = RESULTS / "phase3" / out_name
    out_dir.mkdir(parents=True, exist_ok=True)
    sel_log = out_dir / "worker-selection.jsonl"
    sel_log.write_text("")
    results = {"utc": datetime.now(UTC).isoformat(timespec="seconds"), "model": LLM_MODEL, "prompts": []}
    for pid, kind, prompt, expected, facts in PROMPTS:
        row = {"id": pid, "kind": kind, "prompt": prompt, "expected_workers": expected}
        for arch, fn, agent in (("multi", run_team, team), ("single", run_single, single)):
            tr = UsageTracker()
            try:
                r = fn(agent, prompt, tr)
                r["correct"] = r.get("answer") is not None and check(r["answer"], facts)
            except Exception as exc:  # noqa: BLE001 - record the failure, keep going
                r = {"error": f"{type(exc).__name__}: {str(exc)[:300]}", "correct": False, "usage": tr.as_dict(), "seconds": None}
            row[arch] = r
        m = row["multi"]
        row["routing_as_expected"] = m.get("workers_used") is not None and sorted(set(m["workers_used"])) == sorted(expected)
        with sel_log.open("a") as f:
            for e in m.get("log", []):
                f.write(json.dumps({"prompt": pid, **e}) + "\n")
        results["prompts"].append(row)
        print(f"== {pid} [{kind}] {prompt}")
        for e in m.get("log", []):
            if e["node"] == "supervisor":
                print(f"   supervisor step {e['step']}: -> {e['decision']:<10} | {e['reason'][:95]}")
            else:
                tools = ", ".join(f"{t['tool']}({json.dumps(t['args'])[:60]})" for t in e["tool_calls"]) or "no tool"
                print(f"   {e['node']:<10} ran {e['ms']} ms | tools: {tools}")
        for arch in ("multi", "single"):
            r = row[arch]
            ans = " ".join((r.get("answer") or r.get("error", "")).split())[:230]
            u = r["usage"]
            print(
                f"   {arch.upper():<6} correct={r['correct']!s:<5} calls={u['model_calls']} "
                f"tokens={u['prompt_tokens']}+{u['completion_tokens']} "
                f"time={r['seconds']}s | {ans}"
            )
        print(f"   routing as expected ({'+'.join(expected)}): {row['routing_as_expected']}")
    tot = {
        a: {k: sum(p[a]["usage"][k] for p in results["prompts"]) for k in ("model_calls", "prompt_tokens", "completion_tokens")}
        for a in ("multi", "single")
    }
    for a in ("multi", "single"):
        tot[a]["seconds"] = round(sum(p[a]["seconds"] or 0 for p in results["prompts"]), 2)
        tot[a]["correct"] = sum(p[a]["correct"] for p in results["prompts"])
    results["totals"] = tot
    (out_dir / "run.json").write_text(json.dumps(results, indent=2, default=str))
    print("== totals over 3 prompts")
    for a in ("multi", "single"):
        t = tot[a]
        print(
            f"   {a:<6} correct {t['correct']}/3 | model calls {t['model_calls']} | "
            f"tokens {t['prompt_tokens']}+{t['completion_tokens']} | "
            f"time {t['seconds']} s"
        )
    print(
        "   routing as expected:",
        sum(p["routing_as_expected"] for p in results["prompts"]),
        f"/ 3 | saved results/phase3/{out_name}/run.json",
    )


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="run-latest")
    main(ap.parse_args().out)
