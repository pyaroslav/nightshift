"""Interactive demo: watch Night Shift work an incident, step by step.

    uv run python demo.py --scenario pool-exhaustion --model qwen3:8b
    uv run python demo.py --scenario bad-deploy --ask "Draft the status page update."
"""
from __future__ import annotations

import argparse
import json
import logging
import sqlite3
from pathlib import Path

import sentry_sdk
from rich.console import Console
from rich.panel import Panel

from nightshift import telemetry, world
from nightshift.agent import VARIANTS, Session
from nightshift.power import GpuPower

console = Console()
logging.getLogger("nightshift").addHandler(logging.NullHandler())  # Sentry still gets them; the terminal stays clean


def on_event(kind, **e):
    if kind == "model":
        u = e["usage"]
        console.print(f"[dim]step {e['step']}  model call  {u['seconds']:.1f}s  in={u['input_tokens']} "
                      f"out={u['output_tokens']} tok  {u['joules']:.0f} J[/]")
        if e["text"].strip() and not e["calls"]:
            console.print(Panel(e["text"].strip(), title="Night Shift", border_style="cyan"))
    else:
        colour = "green" if e["ok"] else "red"
        args = json.dumps(e["args"], default=str)
        console.print(f"  [{colour}]{'ok ' if e['ok'] else 'ERR'}[/] [bold]{e['name']}[/]({args[:110]}) "
                      f"[dim]-> {e['chars']} chars[/]")
        if not e["ok"]:
            console.print(f"      [red]{e['text'][:160]}[/]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="pool-exhaustion", choices=list(world.SCENARIOS))
    ap.add_argument("--model", default="qwen3:8b")
    ap.add_argument("--variant", default=list(VARIANTS)[-1], choices=list(VARIANTS))
    ap.add_argument("--ask", action="append", default=[], help="follow-up question (repeatable)")
    ap.add_argument("--interactive", action="store_true", help="keep chatting after the diagnosis")
    a = ap.parse_args()

    sending = telemetry.init(VARIANTS[a.variant].name)
    sentry_sdk.set_user({"username": "oncall-demo"})
    power = GpuPower()
    db = sqlite3.connect(world.build(a.scenario, Path("runs/worlds")))
    sc = world.SCENARIOS[a.scenario]
    s = Session(a.model, VARIANTS[a.variant], db, power, scenario=a.scenario, on_event=on_event)
    console.print(Panel(sc.alert, title=f"02:30 UTC  page  ({a.model}, {a.variant})", border_style="red"))
    r = s.ask(sc.alert)
    if r.diagnosis:
        verdict = world.score(a.scenario, r.diagnosis)
        console.print(Panel(json.dumps(r.diagnosis, indent=2), border_style="green" if verdict["correct"] else "yellow",
                            title="diagnosis: " + ("matches ground truth" if verdict["correct"] else "does NOT match ground truth")))
    else:
        console.print(f"[yellow]no diagnosis submitted (stop={r.stop})[/]")
    console.print(f"[dim]turn 1: {r.steps} model calls, {r.tool_calls} tool calls ({r.tool_errors} failed), "
                  f"{r.input_tokens + r.output_tokens} tokens, {r.seconds:.1f}s, {r.joules / 3600:.3f} Wh "
                  f"= ${r.usd:.6f}[/]")
    questions = list(a.ask)
    while True:
        if questions:
            q = questions.pop(0)
        elif a.interactive:
            q = console.input("[bold]you> [/]").strip()
            if not q:
                break
        else:
            break
        console.print(f"\n[bold]you>[/] {q}")
        s.ask(q)
    power.close()
    telemetry.flush()
    console.print(f"[dim]conversation {s.conversation_id}  trace {r.trace_id}  sentry={'sent' if sending else 'off'}[/]")


if __name__ == "__main__":
    main()
