"""Does each model's chat template still show the model its tools after a tool result?

Ollama renders the prompt on the server and has no endpoint that returns the rendered text,
so this measures it the same way the traces did: by the prompt token count the server reports.
The same conversation is sent twice, once with the tool definitions and once without. On the
first prompt the difference is the size of the tool definitions (about 800 tokens here). If a
later prompt shows less than half of that difference, the template did not render the tools.
(Not simply "no difference": llama3.2's template keeps a 31-token sentence about tools and
drops the definitions themselves.)

Three prompts are checked per model:
  first      system + user                           (tools must be rendered)
  raw        ... + assistant tool call + tool result (what a plain agent loop sends next)
  harness    the same, as Night Shift sends it       (with the one-line user message re-sent)

Exit code is 1 if the tools are missing from `first` or `harness` for any model. A model that
loses them in `raw` is reported, not failed: that is the template behaviour the harness works around.

    uv run python check_templates.py
    uv run python check_templates.py --models mistral-small3.2 llama3.2:3b
"""
from __future__ import annotations

import argparse
import sys

import httpx

from nightshift import llm, tools

MODELS = ["llama3.2:3b", "qwen3:8b", "gemma4:e4b", "mistral-small3.2"]
MIN_TOOL_TOKENS = 100  # seven tool definitions are several hundred tokens in every tokenizer
REANCHOR = {"role": "user", "content": "Continue. Reply with a tool call."}  # same text as agent.py

FIRST = [
    {"role": "system", "content": "You are an on-call engineer. Use the tools."},
    {"role": "user", "content": "ALERT api-gateway: 5xx rate 14%. Find the root cause."},
]
AFTER_TOOL = FIRST + [
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "list_services", "arguments": {}}}]},
    {"role": "tool", "tool_name": "list_services", "content": '["api-gateway", "checkout", "payments"]'},
]
PROMPTS = {"first": FIRST, "raw": AFTER_TOOL, "harness": AFTER_TOOL + [REANCHOR]}


def prompt_tokens(client: httpx.Client, model: str, messages: list[dict], schemas: list[dict] | None) -> int:
    body = {"model": model, "messages": messages, "stream": False, "think": False,
            "options": {"temperature": 0, "num_predict": 1}}
    if schemas:
        body["tools"] = schemas
    r = client.post("/api/chat", json=body)
    if r.status_code == 400 and "think" in r.text:  # model without a thinking mode
        body.pop("think")
        r = client.post("/api/chat", json=body)
    r.raise_for_status()
    return r.json()["prompt_eval_count"]


def check(client: httpx.Client, model: str, schemas: list[dict]) -> dict[str, tuple[int, int]]:
    """{prompt name: (tokens with tools, tokens without tools)}"""
    return {name: (prompt_tokens(client, model, msgs, schemas), prompt_tokens(client, model, msgs, None))
            for name, msgs in PROMPTS.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--models", nargs="+", default=MODELS)
    ap.add_argument("--toolset", default="v3", choices=sorted(tools.TOOLSETS))
    a = ap.parse_args()
    schemas, _ = tools.TOOLSETS[a.toolset]
    failed = False
    print(f"{'model':18} {'prompt':8} {'with tools':>10} {'without':>8} {'difference':>10}  tools rendered")
    with httpx.Client(base_url=llm.OLLAMA, timeout=900) as client:
        for model in a.models:
            counts = check(client, model, schemas)
            size = counts["first"][0] - counts["first"][1]  # what the tool definitions add when rendered
            for name, (with_tools, without) in counts.items():
                diff = with_tools - without
                rendered = diff >= MIN_TOOL_TOKENS and diff >= size / 2
                note = "yes" if rendered else ("NO (the harness re-sends)" if name == "raw" else "NO  <-- FAIL")
                failed |= not rendered and name != "raw"
                print(f"{model:18} {name:8} {with_tools:>10} {without:>8} {diff:>10}  {note}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
