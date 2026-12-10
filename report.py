"""Print the numbers used in the write-up from runs/*.jsonl (the same data Sentry received)."""
from __future__ import annotations

import glob
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

A = lambda s, k, d=None: s["attributes"].get(k, d)


def load(pattern):
    return [json.loads(l) for f in sorted(glob.glob(pattern)) for l in open(f)]


def results_table(title, files):
    rows = load(files)
    if not rows:
        return
    print(f"\n## {title}\n")
    print("| variant | model | correct | model calls / run | failed tool calls | input tok | output tok | s / investigation | Wh | USD |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    groups = defaultdict(list)
    for r in rows:
        groups[(r["variant"], r["model"])].append(r)
    for (variant, model), rs in groups.items():
        t1 = [r for r in rs if r["turn"] == 1]
        print(f"| {variant} | {model} | {sum(r['correct'] for r in t1)}/{len(t1)} | {st.mean(r['steps'] for r in t1):.1f} | "
              f"{sum(r['tool_errors'] for r in rs)} | {sum(r['input_tokens'] for r in rs):,} | "
              f"{sum(r['output_tokens'] for r in rs):,} | {st.mean(r['seconds'] for r in t1):.1f} | "
              f"{sum(r['joules'] for r in rs) / 3600:.2f} | {sum(r['usd'] for r in rs):.5f} |")
    by_variant = defaultdict(list)
    for r in rows:
        by_variant[r["variant"]].append(r)
    print("\n| variant | correct | failed tool calls | input tok | output tok | Wh | USD | USD per correct diagnosis |")
    print("|---|---|---|---|---|---|---|---|")
    for v, rs in by_variant.items():
        t1 = [r for r in rs if r["turn"] == 1]
        ok = sum(r["correct"] for r in t1)
        usd = sum(r["usd"] for r in rs)
        print(f"| {v} | {ok}/{len(t1)} | {sum(r['tool_errors'] for r in rs)} | {sum(r['input_tokens'] for r in rs):,} | "
              f"{sum(r['output_tokens'] for r in rs):,} | {sum(r['joules'] for r in rs) / 3600:.2f} | {usd:.5f} | "
              f"{(usd / ok if ok else float('nan')):.6f} |")
    print("\nper scenario (turn 1): " + "; ".join(
        f"{v}: " + ", ".join(f"{sc}={sum(r['correct'] for r in rs if r['turn'] == 1 and r['scenario'] == sc)}"
                             for sc in dict.fromkeys(r["scenario"] for r in rs))
        for v, rs in by_variant.items()))


def span_stats(path):
    sp = load(path)
    if not sp:
        return
    chats = [s for s in sp if A(s, "sentry.op") == "gen_ai.chat"]
    tools = [s for s in sp if A(s, "sentry.op") == "gen_ai.execute_tool"]
    print(f"\n### spans: {Path(path).name}  ({len(chats)} model calls, {len(tools)} tool calls)\n")
    print("| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for m in dict.fromkeys(A(s, "gen_ai.request.model") for s in chats):
        c = [s for s in chats if A(s, "gen_ai.request.model") == m]
        d = sorted(s["end_timestamp"] - s["start_timestamp"] for s in c)
        tin = [A(s, "gen_ai.usage.input_tokens", 0) for s in c]
        print(f"| {m} | {len(c)} | {st.mean(d):.2f} | {d[int(len(d) * .95) - 1]:.2f} | {st.mean(tin):.0f} | {max(tin)} | "
              f"{st.mean(A(s, 'gen_ai.usage.output_tokens', 0) for s in c):.0f} | "
              f"{st.mean(A(s, 'gen_ai.response.tokens_per_second', 0) for s in c):.0f} | "
              f"{st.mean(A(s, 'nightshift.gpu.watts_avg', 0) for s in c):.0f} | {max(A(s, 'ollama.load_ms', 0) for s in c) / 1000:.1f} |")
    print("\n| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |")
    print("|---|---|---|---|---|---|---|")
    for t in dict.fromkeys(A(s, "gen_ai.tool.name") for s in tools):
        c = [s for s in tools if A(s, "gen_ai.tool.name") == t]
        ch = [A(s, "nightshift.tool.result_chars", 0) for s in c]
        print(f"| {t} | {len(c)} | {sum(s['status'] == 'error' for s in c)} | {sum(bool(A(s, 'nightshift.tool.duplicate')) for s in c)} | "
              f"{sum(A(s, 'gen_ai.tool.call.result') == '[]' for s in c)} | {st.mean(ch):.0f} | {max(ch)} |")
    drops = defaultdict(int)
    by_run = defaultdict(list)
    for s in sorted(chats, key=lambda s: s["start_timestamp"]):
        by_run[s["trace_id"]].append(s)
    for run in by_run.values():
        for a, b in zip(run, run[1:]):
            if A(b, "gen_ai.usage.input_tokens", 0) < A(a, "gen_ai.usage.input_tokens", 0) and not A(b, "nightshift.tools_reanchored"):
                drops[A(b, "gen_ai.request.model")] += 1
    print("\ninput tokens fell between consecutive calls of one run (template dropped tools):", dict(drops) or "never")
    print("calls sent with re-anchored tools:", dict((m, sum(bool(A(s, 'nightshift.tools_reanchored')) for s in chats if A(s, 'gen_ai.request.model') == m))
                                                      for m in dict.fromkeys(A(s, "gen_ai.request.model") for s in chats)))


if __name__ == "__main__":
    results_table("Tuning scenarios (6)", "runs/results-[bf]*[!t].jsonl")
    results_table("Held-out scenarios (2)", "runs/results-*-heldout.jsonl")
    for f in sorted(glob.glob("runs/spans-*.jsonl")):
        span_stats(f)
