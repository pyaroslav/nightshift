"""The agent loop: invoke_agent -> (chat -> execute_tool*)* , all as Sentry spans."""
from __future__ import annotations

import json
import logging
import sqlite3
import time
import uuid
from dataclasses import dataclass, field

import sentry_sdk
import sentry_sdk.ai

from . import llm, tools
from .power import GpuPower

AGENT_NAME = "Night Shift"
log = logging.getLogger("nightshift")

PROMPT_V1 = """You are Night Shift, an on-call triage agent for an e-commerce platform.
An alert has fired. Investigate with the tools, find the root cause, then call submit_diagnosis.
deploy_id is the deploy or config change that caused the incident, or "none" if no deploy caused it.
The current time is 2026-12-09T02:30:00Z."""


@dataclass
class Variant:
    name: str
    toolset: str = "v1"
    system_prompt: str = PROMPT_V1
    options: dict = field(default_factory=lambda: {"temperature": 0, "seed": 7})
    think: bool | None = None          # None = model default
    max_steps: int = 12
    nudge_on_no_tool: bool = False     # v2: if the model answers in prose before submitting, ask once more
    reanchor_tools: bool = True        # v2: see DROPS_TOOLS_AFTER_FIRST_CALL
    auto_reanchor: bool = False        # round 2: detect dropped tool definitions from token counts instead
    max_nudges: int = 1
    dedupe_calls: bool = False         # round 3: answer an identical repeated call with a short reminder


PROMPT_V2 = """You are Night Shift, an on-call triage agent for an e-commerce platform.
An alert has fired. The current time is 2026-12-09T02:30:00Z.

The service named in the alert is usually only where the problem is visible. Work like this:
1. get_dependencies on the alerting service, then search_logs on it to see which dependency it complains about.
2. Follow that dependency and repeat. The root cause is the deepest service whose own logs explain the failure.
   Read the log examples closely: they often name another service, a deploy id, or a resource that ran out.
3. list_deploys (all services). A deploy is the cause only if the root-cause service's logs or behaviour point to it.
   A deploy that merely happened recently on some other service is not evidence. If nothing was deployed that
   explains it, deploy_id is "none".
4. Call submit_diagnosis. Never answer in plain text before submit_diagnosis has been accepted."""

# Round 4, from the traces of "fixed-r3": on the pool-exhaustion incident the models stopped at a starved client
# or at the exhausted database, although the database's own log named the client using the connections up.
# Rule 2 of PROMPT_V2 ("the deepest service whose own logs explain the failure") pointed them there.
PROMPT_V3 = PROMPT_V2.replace(
    "3. list_deploys",
    """   A service that cannot get a connection, disk space, memory or quota is a victim: follow it to the shared
   resource. If that resource ran out, the root cause is the client that is using it up, not the resource and
   not the other clients it starves. Look for a log line that breaks usage down by client, then check that client.
3. list_deploys""")

# Round 5, from the traces of "fixed-r4": the new rule was over-applied. On the full-disk incident, where no client
# is to blame, models named a client anyway; and one model named the database together with the client's deploy.
PROMPT_V4 = PROMPT_V2.replace(
    "3. list_deploys",
    """   A service that cannot get a connection, disk space, memory or quota is a victim, not the cause: follow it
   to the shared resource it depends on and read that resource's own logs.
   - If those logs name a client that is using the resource up (a per-client breakdown), that client is the
     root cause. Check that client's logs and deploys.
   - If they do not name a client, the resource service itself is the root cause.
3. list_deploys""").replace(
    "4. Call submit_diagnosis.",
    "4. Call submit_diagnosis. root_cause_service and deploy_id must belong together: if you name a deploy, the\n"
    "   root-cause service is the service that deploy was made on.")

VARIANTS = {
    "baseline": Variant("baseline"),
    # what the baseline traces led to: v2 tools, a procedure in the prompt, one nudge instead of a silent stop
    "fixed": Variant("fixed", toolset="v2", system_prompt=PROMPT_V2, nudge_on_no_tool=True),
    # ablation: the v2 tools and the nudge, but the ORIGINAL prompt. Separates tool fixes from prompt fixes.
    "fixed-tools-only": Variant("fixed-tools-only", toolset="v2", nudge_on_no_tool=True),
    # round 2, from the traces of "fixed": new-pattern hints in search_logs, dropped-tool detection, 2 nudges
    "fixed-r2": Variant("fixed-r2", toolset="v3", system_prompt=PROMPT_V2, nudge_on_no_tool=True,
                        auto_reanchor=True, max_nudges=2),
    # round 3, from the traces of "fixed-r2": the smallest model repeated the same call up to 5 times
    "fixed-r3": Variant("fixed-r3", toolset="v3", system_prompt=PROMPT_V2, nudge_on_no_tool=True,
                        auto_reanchor=True, max_nudges=2, dedupe_calls=True),
    # round 4: one more rule in the prompt, about shared resources that run out
    "fixed-r4": Variant("fixed-r4", toolset="v3", system_prompt=PROMPT_V3, nudge_on_no_tool=True,
                        auto_reanchor=True, max_nudges=2, dedupe_calls=True),
    # round 5: the round-4 rule, limited to cases where the resource's own logs name a client
    "fixed-r5": Variant("fixed-r5", toolset="v3", system_prompt=PROMPT_V4, nudge_on_no_tool=True,
                        auto_reanchor=True, max_nudges=2, dedupe_calls=True),
    # same as fixed-r3 with model "thinking" switched off, to see what the reasoning tokens buy
    "fixed-r3-nothink": Variant("fixed-r3-nothink", toolset="v3", system_prompt=PROMPT_V2, nudge_on_no_tool=True,
                                auto_reanchor=True, max_nudges=2, dedupe_calls=True, think=False),
}

# Chat templates that stop sending the tool list once the last user message is more than one
# message back (seen in the traces as input tokens going DOWN while the history grew).
DROPS_TOOLS_AFTER_FIRST_CALL = ("mistral-small3.2",)


@dataclass
class TurnResult:
    text: str = ""
    diagnosis: dict | None = None
    steps: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    duplicate_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    llm_seconds: float = 0.0
    joules: float = 0.0
    usd: float = 0.0
    seconds: float = 0.0
    trace_id: str = ""
    stop: str = ""


class Session:
    """One incident conversation. Keeps history across turns."""

    def __init__(self, model: str, variant: Variant, db: sqlite3.Connection, power: GpuPower,
                 scenario: str = "adhoc", on_event=None):
        self.model, self.variant, self.db, self.power, self.scenario = model, variant, db, power, scenario
        self.conversation_id = f"inc_{scenario}_{uuid.uuid4().hex[:10]}"
        self.messages: list[dict] = [{"role": "system", "content": variant.system_prompt}]
        self.turn = 0
        self.on_event = on_event or (lambda *a, **k: None)
        self.ctx: dict = {}  # per-conversation tool state (which tools have been called)
        self.seen: set = set()
        self.reanchor = False  # set when the traces' own signal says the template dropped the tools

    def _tool(self, name: str, args, res: TurnResult) -> tuple[str, bool]:
        schemas, _ = tools.TOOLSETS[self.variant.toolset]
        desc = next((s["function"]["description"] for s in schemas if s["function"]["name"] == name), "")
        attrs = {"sentry.op": "gen_ai.execute_tool", "gen_ai.operation.name": "execute_tool",
                 "gen_ai.agent.name": AGENT_NAME, "gen_ai.tool.name": name, "gen_ai.tool.description": desc,
                 "gen_ai.tool.call.arguments": json.dumps(args, default=str),
                 "nightshift.scenario": self.scenario, "nightshift.model": self.model}
        with sentry_sdk.start_span(name=f"execute_tool {name}", attributes=attrs) as span:
            res.tool_calls += 1
            key = (name, json.dumps(args, sort_keys=True, default=str))
            if self.variant.dedupe_calls and key in self.seen and name != "submit_diagnosis":
                span.set_attribute("nightshift.tool.duplicate", True)
                res.duplicate_calls += 1
                text = ("DUPLICATE: you already made this exact call and the result has not changed. Do not repeat it. "
                        "Look at a different service, call list_deploys with no arguments, or call submit_diagnosis.")
                span.set_attribute("gen_ai.tool.call.result", text)
                span.set_attribute("nightshift.tool.result_chars", len(text))
                self.on_event("tool", name=name, args=args, ok=True, chars=len(text), text=text)
                return text, True
            self.seen.add(key)
            try:
                text = tools.to_text(tools.run_tool(self.variant.toolset, self.db, name, args, self.ctx))
                ok = True
            except (tools.ToolError, TypeError, ValueError) as exc:
                # the agent's mistake: mark the span failed, hand the message back so it can retry
                span.status = "error"
                span.set_attribute("error.type", type(exc).__name__)
                span.set_attribute("sentry.status.message", str(exc)[:300])
                text, ok = f"ERROR: {exc}", False
                res.tool_errors += 1
                log.warning("tool call failed: %s(%s) -> %s [model=%s scenario=%s]", name,
                            json.dumps(args, default=str)[:200], exc, self.model, self.scenario)
            span.set_attribute("gen_ai.tool.call.result", llm._clip(text))
            span.set_attribute("nightshift.tool.result_chars", len(text))
        self.on_event("tool", name=name, args=args, ok=ok, chars=len(text), text=text)
        return text, ok

    def ask(self, user_text: str) -> TurnResult:
        self.turn += 1
        v, res, t_start = self.variant, TurnResult(), time.monotonic()
        sentry_sdk.new_trace()  # one trace per agent run; the conversation id ties the turns together
        sentry_sdk.ai.set_conversation_id(self.conversation_id)
        self.messages.append({"role": "user", "content": user_text})
        tag = {"nightshift.scenario": self.scenario, "nightshift.variant": v.name,
               "nightshift.model": self.model, "nightshift.turn": self.turn}
        attrs = {"sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent",
                 "gen_ai.agent.name": AGENT_NAME, "gen_ai.provider.name": "ollama",
                 "gen_ai.request.model": self.model, "gen_ai.system_instructions": v.system_prompt,
                 "gen_ai.input.messages": json.dumps(llm.otel_messages([self.messages[-1]])), **tag}
        with sentry_sdk.start_span(name=f"invoke_agent {AGENT_NAME}", attributes=attrs) as span:
            res.trace_id = span.trace_id
            schemas, _ = tools.TOOLSETS[v.toolset]
            nudges, prev_in = 0, 0
            try:
                for step in range(1, v.max_steps + 1):
                    res.steps = step
                    send = self.messages
                    known = v.reanchor_tools and self.model.startswith(DROPS_TOOLS_AFTER_FIRST_CALL)
                    if v.toolset != "v1" and self.messages[-1]["role"] == "tool" and (known or self.reanchor):
                        # not stored in history: only makes the template render the tool list again
                        send = self.messages + [{"role": "user", "content": "Continue. Reply with a tool call."}]
                    out = llm.chat(self.model, send, schemas, agent_name=AGENT_NAME, power=self.power,
                                   options=v.options, think=v.think, prev_input_tokens=prev_in,
                                   extra_attrs={**tag, "nightshift.step": step,
                                                "nightshift.tools_reanchored": send is not self.messages})
                    u, msg = out["usage"], out["message"]
                    if (v.auto_reanchor and not self.reanchor and send is self.messages
                            and self.messages[-1]["role"] == "tool" and 0 < u["input_tokens"] < prev_in):
                        # the history got longer but the prompt got shorter: the chat template has
                        # stopped rendering the tool definitions. Re-anchor from now on.
                        self.reanchor = True
                        log.warning("chat template dropped tool definitions: input tokens fell %s -> %s "
                                    "[model=%s]", prev_in, u["input_tokens"], self.model)
                    prev_in = u["input_tokens"]
                    res.input_tokens += u["input_tokens"]; res.output_tokens += u["output_tokens"]
                    res.llm_seconds += u["seconds"]; res.joules += u["joules"]; res.usd += u["usd"]
                    calls = msg.get("tool_calls") or []
                    self.messages.append({"role": "assistant", "content": msg.get("content", ""),
                                          **({"tool_calls": calls} if calls else {})})
                    self.on_event("model", step=step, text=msg.get("content", ""), calls=calls, usage=u)
                    if not calls:
                        if v.nudge_on_no_tool and self.turn == 1 and not res.diagnosis and nudges < v.max_nudges:
                            nudges += 1
                            self.messages.append({"role": "user", "content": (
                                "You have not called submit_diagnosis yet. Call it now." if v.max_nudges == 1 else
                                "That was text, not a tool call. Reply with a tool call only: keep investigating, "
                                "or call submit_diagnosis.")})
                            continue
                        res.text, res.stop = msg.get("content", ""), "answer"
                        break
                    for tc in calls:
                        name, args = tc["function"]["name"], tc["function"].get("arguments") or {}
                        text, ok = self._tool(name, args, res)
                        self.messages.append({"role": "tool", "tool_name": name, "content": text})
                        if name == "submit_diagnosis" and ok:
                            res.diagnosis = args
                    if res.diagnosis:
                        res.text, res.stop = json.dumps(res.diagnosis), "submitted"
                        break
                else:
                    res.stop = "max_steps"
                    span.status = "error"
                    span.set_attribute("error.type", "MaxStepsExceeded")
            except Exception as exc:
                res.stop = f"crash:{type(exc).__name__}"
                span.status = "error"
                span.set_attribute("error.type", type(exc).__name__)
                sentry_sdk.capture_exception(exc)
            res.seconds = time.monotonic() - t_start
            span.set_attributes({
                "gen_ai.output.messages": json.dumps([{"role": "assistant",
                                                      "parts": [{"type": "text", "content": llm._clip(res.text)}]}]),
                "nightshift.stop_reason": res.stop, "nightshift.nudges": nudges, "nightshift.steps": res.steps,
                "nightshift.tool_calls": res.tool_calls, "nightshift.tool_errors": res.tool_errors,
                "nightshift.duplicate_calls": res.duplicate_calls,
                "nightshift.input_tokens": res.input_tokens, "nightshift.output_tokens": res.output_tokens,
                "nightshift.joules": round(res.joules, 2), "nightshift.usd": res.usd,
            })
        return res
