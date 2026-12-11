"""One Ollama chat call, wrapped in a Sentry `gen_ai.chat` span.

Ollama is not one of the SDK's auto-instrumented providers, so the span is
built by hand following Sentry's gen_ai span conventions.
"""
from __future__ import annotations

import json
import os
import time

import httpx
import sentry_sdk

from .power import GpuPower

OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
ATTR_CHARS = 4000  # cap per-message text stored on a span; the model still gets the full text
_client = httpx.Client(base_url=OLLAMA, timeout=900)


def _clip(text: str) -> str:
    text = text or ""
    return text if len(text) <= ATTR_CHARS else text[:ATTR_CHARS] + f"... [clipped {len(text) - ATTR_CHARS} chars]"


def otel_messages(messages: list[dict]) -> list[dict]:
    """Ollama messages -> the {role, parts[]} shape Sentry's Conversations view reads."""
    out = []
    for m in messages:
        if m["role"] == "system":
            continue  # goes in gen_ai.system_instructions
        parts = []
        if m["role"] == "tool":
            parts.append({"type": "tool_call_response", "name": m.get("tool_name"), "result": _clip(m["content"])})
        else:
            if m.get("content"):
                parts.append({"type": "text", "content": _clip(m["content"])})
            for tc in m.get("tool_calls") or []:
                parts.append({"type": "tool_call", "name": tc["function"]["name"],
                              "arguments": tc["function"].get("arguments")})
        out.append({"role": m["role"], "parts": parts})
    return out


def chat(model: str, messages: list[dict], tools: list[dict], *, agent_name: str, power: GpuPower,
         options: dict | None = None, think: bool | None = None, extra_attrs: dict | None = None,
         prev_input_tokens: int = 0) -> dict:
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    attrs = {
        "sentry.op": "gen_ai.chat",
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "ollama",
        "gen_ai.request.model": model,
        "gen_ai.agent.name": agent_name,
        "gen_ai.system_instructions": system,
        "gen_ai.input.messages": json.dumps(otel_messages(messages)),
        "gen_ai.tool.definitions": json.dumps(tools),
        **(extra_attrs or {}),
    }
    for k, v in (options or {}).items():
        if k in ("temperature", "seed"):
            attrs[f"gen_ai.request.{k}"] = str(v) if k == "seed" else v
        else:
            attrs[f"ollama.option.{k}"] = v
    body = {"model": model, "messages": messages, "tools": tools, "stream": False, "options": options or {}}
    if think is not None:
        body["think"] = think

    with sentry_sdk.start_span(name=f"chat {model}", attributes=attrs) as span:
        t0 = time.monotonic()
        try:
            r = _client.post("/api/chat", json=body)
            if r.status_code >= 400:
                raise RuntimeError(f"ollama {r.status_code}: {r.text[:300]}")
            data = r.json()
        except Exception as exc:
            span.status = "error"
            span.set_attribute("error.type", type(exc).__name__)
            span.set_attribute("sentry.status.message", str(exc)[:300])
            raise
        t1 = time.monotonic()
        msg = data["message"]
        tin, tout = data.get("prompt_eval_count", 0), data.get("eval_count", 0)
        # The history only grows, so a prompt shorter than the previous one after a tool result means the
        # chat template stopped rendering something (in practice: the tool definitions). Alert on this.
        dropped = bool(prev_input_tokens and messages[-1]["role"] == "tool" and 0 < tin < prev_input_tokens)
        span.set_attributes({"nightshift.tools_dropped": dropped,
                             "nightshift.input_tokens_delta": tin - prev_input_tokens if prev_input_tokens else 0})
        span.set_attributes({
            "gen_ai.response.model": data.get("model", model),
            "gen_ai.output.messages": json.dumps(otel_messages([msg])),
            "gen_ai.response.finish_reasons": json.dumps([data.get("done_reason", "stop")]),
            "gen_ai.usage.input_tokens": tin,
            "gen_ai.usage.output_tokens": tout,
            "gen_ai.usage.total_tokens": tin + tout,
            "ollama.load_ms": round(data.get("load_duration", 0) / 1e6, 1),
            "ollama.prompt_eval_ms": round(data.get("prompt_eval_duration", 0) / 1e6, 1),
            "ollama.eval_ms": round(data.get("eval_duration", 0) / 1e6, 1),
            "nightshift.tool_calls_requested": len(msg.get("tool_calls") or []),
            "nightshift.thinking_chars": len(msg.get("thinking") or ""),
        })
        if data.get("eval_duration"):
            span.set_attribute("gen_ai.response.tokens_per_second", round(tout / (data["eval_duration"] / 1e9), 1))
        usage = {"input_tokens": tin, "output_tokens": tout, "seconds": t1 - t0, "joules": 0.0, "usd": 0.0}
        p = power.window(t0, t1)
        if p:  # electricity cost of this call; Sentry keeps custom gen_ai.cost.* values as-is
            pe, ev = data.get("prompt_eval_duration", 0), data.get("eval_duration", 0)
            share_in = pe / (pe + ev) if (pe + ev) else 0.5
            span.set_attributes({
                "gen_ai.cost.total_tokens": p["usd"],
                "gen_ai.cost.input_tokens": p["usd"] * share_in,
                "gen_ai.cost.output_tokens": p["usd"] * (1 - share_in),
                "nightshift.gpu.watts_avg": p["watts"],
                "nightshift.gpu.joules": p["joules"],
            })
            usage.update(joules=p["joules"], usd=p["usd"])
        return {"message": msg, "usage": usage}


def warm(model: str) -> float:
    """Load the model into VRAM before an agent run, as its own span, so cold starts
    stop hiding inside the first gen_ai.chat span of a run."""
    sentry_sdk.new_trace()
    with sentry_sdk.start_span(name=f"load {model}", attributes={"sentry.op": "nightshift.model_load",
                                                                  "gen_ai.request.model": model}) as span:
        t0 = time.monotonic()
        r = _client.post("/api/generate", json={"model": model, "prompt": "", "stream": False})
        span.set_attribute("ollama.load_ms", round(r.json().get("load_duration", 0) / 1e6, 1))
        return time.monotonic() - t0
