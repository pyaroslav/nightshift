"""Run every scenario on every model and send the traces to Sentry.

    SENTRY_DSN=... uv run python run_eval.py --variant baseline
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

import sentry_sdk
from rich.console import Console
from rich.table import Table

from nightshift import llm, telemetry, world
from nightshift.agent import VARIANTS, Session
from nightshift.power import GpuPower

MODELS = ["llama3.2:3b", "qwen3:8b", "gemma4:e4b", "mistral-small3.2:latest"]
FOLLOW_UPS = [
    "Write a two-sentence status page update for customers. Do not name internal services.",
    "What exact command should the on-call engineer run now, and which metric confirms recovery?",
]
console = Console()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="baseline", choices=list(VARIANTS))
    ap.add_argument("--models", nargs="*", default=MODELS)
    ap.add_argument("--scenarios", nargs="*", default=world.TUNING, help="default: the six tuning scenarios")
    ap.add_argument("--held-out", action="store_true", help="run the two held-out scenarios instead")
    ap.add_argument("--fresh", action="store_true", help="run the four blind-written scenarios instead")
    ap.add_argument("--no-followups", action="store_true")
    ap.add_argument("--results-suffix", default="")
    ap.add_argument("--reps", type=int, default=1, help="repeat every (model, scenario) this many times")
    a = ap.parse_args()

    variant = VARIANTS[a.variant]
    if a.held_out:
        a.scenarios = world.HELD_OUT
    if a.fresh:
        a.scenarios = world.FRESH
    sending = telemetry.init(variant.name)
    console.print(f"[bold]Night Shift eval[/] variant={variant.name} sentry={'on' if sending else 'OFF (no SENTRY_DSN)'}")
    power = GpuPower()
    time.sleep(0.5)
    out = Path("runs") / f"results-{variant.name}{a.results_suffix}.jsonl"
    rows = []
    for model in a.models:
        if variant.name != "baseline":
            console.print(f"[dim]loaded {model} in {llm.warm(model):.1f}s[/]")
        for key in [k for _ in range(a.reps) for k in a.scenarios]:
            sc = world.SCENARIOS[key]
            db = sqlite3.connect(world.build(key, Path("runs/worlds")))
            sentry_sdk.set_user({"username": "oncall-demo"})
            s = Session(model, variant, db, power, scenario=key)
            r = s.ask(sc.alert)
            sc_score = world.score(key, r.diagnosis)
            row = {"variant": variant.name, "model": model, "scenario": key, "turn": 1, **sc_score,
                   "stop": r.stop, "steps": r.steps, "tool_calls": r.tool_calls, "tool_errors": r.tool_errors,
                   "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
                   "seconds": round(r.seconds, 2), "joules": round(r.joules, 1), "usd": r.usd,
                   "trace_id": r.trace_id, "conversation_id": s.conversation_id, "diagnosis": r.diagnosis}
            rows.append(row)
            mark = "[green]correct[/]" if row["correct"] else "[red]wrong[/]"
            console.print(f"{model:26} {key:16} {mark} stop={r.stop} steps={r.steps} tools={r.tool_calls} "
                          f"errs={r.tool_errors} in={r.input_tokens} out={r.output_tokens} {r.seconds:.1f}s")
            if not a.no_followups:
                for q in FOLLOW_UPS:
                    f = s.ask(q)
                    rows.append({"variant": variant.name, "model": model, "scenario": key, "turn": s.turn,
                                 "stop": f.stop, "steps": f.steps, "tool_calls": f.tool_calls,
                                 "tool_errors": f.tool_errors, "input_tokens": f.input_tokens,
                                 "output_tokens": f.output_tokens, "seconds": round(f.seconds, 2),
                                 "joules": round(f.joules, 1), "usd": f.usd, "trace_id": f.trace_id,
                                 "conversation_id": s.conversation_id, "text": f.text[:600]})
            db.close()
            with out.open("a") as fh:
                for row in rows[-(1 if a.no_followups else 1 + len(FOLLOW_UPS)):]:
                    fh.write(json.dumps(row) + "\n")
            telemetry.flush()
    power.close()
    telemetry.flush()

    t = Table(title=f"variant={variant.name} (turn 1 = the investigation)")
    for c in ["model", "correct", "avg steps", "tool errs", "in tok", "out tok", "avg s", "Wh", "USD"]:
        t.add_column(c)
    for model in a.models:
        m = [r for r in rows if r["model"] == model and r["turn"] == 1]
        allr = [r for r in rows if r["model"] == model]
        if not m:
            continue
        t.add_row(model, f"{sum(r['correct'] for r in m)}/{len(m)}", f"{sum(r['steps'] for r in m)/len(m):.1f}",
                  str(sum(r["tool_errors"] for r in allr)), str(sum(r["input_tokens"] for r in allr)),
                  str(sum(r["output_tokens"] for r in allr)), f"{sum(r['seconds'] for r in m)/len(m):.1f}",
                  f"{sum(r['joules'] for r in allr)/3600:.2f}", f"{sum(r['usd'] for r in allr):.5f}")
    console.print(t)


if __name__ == "__main__":
    main()
