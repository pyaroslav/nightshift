"""Tools the agent can call. Each takes the scenario's SQLite connection.

`TOOLS_V1` is the first version I wrote. `TOOLS_V2` is what the Sentry traces
pushed me to (see README / the DEV post for the before and after).
"""
from __future__ import annotations

import difflib
import json
import re
import sqlite3
from typing import Any, Callable

from .world import METRIC_NAMES, RUNBOOKS, SERVICES


class ToolError(Exception):
    """A tool call the agent got wrong (bad name, bad arguments)."""


def _service(name: Any, strict: bool) -> str:
    name = str(name or "").strip()
    if name in SERVICES:
        return name
    if not strict:  # v2: repair near misses instead of failing the call
        hit = difflib.get_close_matches(name.lower(), list(SERVICES), n=1, cutoff=0.5)
        if hit:
            return hit[0]
    raise ToolError(f"unknown service '{name}'. Valid services: {', '.join(SERVICES)}")


# ---------------------------------------------------------------- v1 tools
def list_services(db, **_):
    return [{"service": s, "depends_on": d} for s, d in SERVICES.items()]


def get_dependencies(db, service=None, **_):
    s = _service(service, strict=True)
    return {"service": s, "depends_on": SERVICES[s],
            "used_by": [k for k, v in SERVICES.items() if s in v]}


def search_logs(db, service=None, level=None, contains=None, limit=200, **_):
    s = _service(service, strict=True)
    q, args = "select ts, service, level, host, pod, request_id, message from logs where service=?", [s]
    if level:
        q += " and level=?"; args.append(str(level).upper())
    if contains:
        q += " and message like ?"; args.append(f"%{contains}%")
    q += " order by ts desc limit ?"; args.append(int(limit or 200))
    cols = ["ts", "service", "level", "host", "pod", "request_id", "message"]
    return [dict(zip(cols, r)) for r in db.execute(q, args)]


def get_metrics(db, service=None, metric=None, **_):
    s = _service(service, strict=True)
    if metric not in METRIC_NAMES:
        raise ToolError(f"unknown metric '{metric}'. Valid metrics: {', '.join(METRIC_NAMES)}")
    rows = db.execute("select ts, value from metrics where service=? and metric=? order by ts", [s, metric]).fetchall()
    if not rows:
        raise ToolError(f"metric '{metric}' is not reported by {s}")
    return [{"ts": t, "value": v} for t, v in rows]


def list_deploys(db, service=None, **_):
    q, args = "select id, service, ts, author, summary from deploys", []
    if service:
        q += " where service=?"; args.append(_service(service, strict=True))
    cols = ["deploy_id", "service", "deployed_at", "author", "summary"]
    return [dict(zip(cols, r)) for r in db.execute(q + " order by ts desc", args)]


def get_runbook(db, topic=None, **_):
    topic = str(topic or "").lower().strip()
    if topic not in RUNBOOKS:
        raise ToolError(f"no runbook '{topic}'. Available: {', '.join(RUNBOOKS)}")
    return {"topic": topic, "text": RUNBOOKS[topic]}


def submit_diagnosis(db, root_cause_service=None, cause=None, deploy_id=None, recommended_action=None, **_):
    if not root_cause_service or not cause:
        raise ToolError("root_cause_service and cause are required")
    return {"accepted": True}


def _fn(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required}}}


S = {"type": "string"}
SCHEMAS_V1 = [
    _fn("list_services", "List all services and what they depend on.", {}, []),
    _fn("get_dependencies", "Get upstream and downstream dependencies of a service.", {"service": S}, ["service"]),
    _fn("search_logs", "Search logs of a service.",
        {"service": S, "level": S, "contains": S, "limit": {"type": "integer"}}, ["service"]),
    _fn("get_metrics", "Get the last hour of a metric for a service.", {"service": S, "metric": S}, ["service", "metric"]),
    _fn("list_deploys", "List recent deploys.", {"service": S}, []),
    _fn("get_runbook", "Read a runbook.", {"topic": S}, ["topic"]),
    _fn("submit_diagnosis", "Submit the final diagnosis.",
        {"root_cause_service": S, "cause": S, "deploy_id": S, "recommended_action": S},
        ["root_cause_service", "cause"]),
]
IMPL_V1: dict[str, Callable] = {f.__name__: f for f in
    [list_services, get_dependencies, search_logs, get_metrics, list_deploys, get_runbook, submit_diagnosis]}

# ---------------------------------------------------------------- v2 tools
# Every change below answers something the baseline traces showed:
#  - 15 of 21 search_logs calls returned "[]" with status ok (substring filter matched nothing)
#  - one search_logs call returned 41,500 characters of near-identical rows
#  - 17 get_metrics calls failed on guessed metric names; each success cost ~2,000 chars
#  - unknown arguments ("services", "metrics", "diagnosis") were silently ignored
#  - submit_diagnosis accepted a first-step guess with deploy_id="list_deploys"
_DIGITS = re.compile(r"\b[0-9a-f]{8,}\b|\d+")
_ALIASES = {"error": "error_rate_pct", "5xx": "error_rate_pct", "failure": "error_rate_pct",
            "latency": "p95_latency_ms", "p95": "p95_latency_ms", "connection": "connections_used",
            "disk": "disk_used_pct", "evict": "evicted_keys_per_s", "memory": "memory_used_pct", "cpu": "cpu_pct"}
_LEVELS = {"ERROR": ["ERROR"], "WARN": ["WARN"], "WARNING": ["WARN"], "INFO": ["INFO"], "DEBUG": ["DEBUG"]}


def _grouped(db, service, levels, contains=None, limit=8):
    q = f"select ts, level, message from logs where service=? and level in ({','.join('?' * len(levels))})"
    args = [service, *levels]
    if contains:
        q += " and message like ?"; args.append(f"%{contains}%")
    groups: dict[tuple, list] = {}
    for ts, level, message in db.execute(q + " order by ts", args):
        g = groups.setdefault((level, _DIGITS.sub("N", message)), [0, ts, ts, message])
        g[0] += 1; g[2] = ts
    top = sorted(groups.items(), key=lambda kv: -kv[1][0])[:limit]
    return [{"count": g[0], "level": k[0], "first_seen": g[1][11:19], "last_seen": g[2][11:19], "example": g[3]}
            for k, g in top]


def _is_new(first_seen: str) -> bool:
    return first_seen >= "02:00:00"  # first appeared in the last 30 minutes of the world clock


def search_logs_v3(db, ctx, service=None, level=None, contains=None, limit=8):
    """v2 plus: flag patterns that only started in the last 30 min, and when the caller filters to
    one level, still surface new patterns from the other level (round 2: every model asked for
    level=ERROR and so never saw the one WARN line that named the culprit)."""
    out = search_logs_v2(db, ctx, service, level, contains, limit)
    for p in out["patterns"]:
        p["new_in_last_30m"] = _is_new(p["first_seen"])
    out["patterns"].sort(key=lambda p: (not p["new_in_last_30m"], -p["count"]))
    if len(out["levels"]) == 1 and out["levels"][0] in ("ERROR", "WARN"):
        other = "WARN" if out["levels"][0] == "ERROR" else "ERROR"
        extra = [p for p in _grouped(db, out["service"], [other], None, 15) if _is_new(p["first_seen"])][:4]
        if extra:
            out[f"new_{other}_patterns_you_did_not_ask_for"] = extra
    return out


def list_deploys_v3(db, ctx, service=None):
    out = list_deploys_v2(db, ctx, service)
    if service:
        n = db.execute("select count(*) from deploys").fetchone()[0] - len(out["deploys"])
        if n:
            out["note"] = f"{n} more deploy(s) on other services in this window. Call list_deploys with no service to see them."
    return out


def search_logs_v2(db, ctx, service=None, level=None, contains=None, limit=8):
    s = _service(service, strict=False)
    levels = _LEVELS.get(str(level or "").upper(), ["ERROR", "WARN"])
    limit = max(1, min(int(limit or 8), 15))
    out = {"service": s, "levels": levels, "window": "last 2h", "grouped_by": "message pattern"}
    rows = _grouped(db, s, levels, contains, limit)
    if contains and not rows:  # never hand back a silent empty result
        rows = _grouped(db, s, levels, None, limit)
        out["note"] = (f"no {'/'.join(levels)} line contains '{contains}'. "
                       f"Showing the most frequent {'/'.join(levels)} patterns for {s} instead.")
    if not rows:
        out["note"] = f"{s} logged no {'/'.join(levels)} lines in the last 2h."
    out["patterns"] = rows
    return out


def _metric(name):
    name = str(name or "").strip().lower()
    if name in METRIC_NAMES:
        return name
    for key, real in _ALIASES.items():
        if key in name:
            return real
    hit = difflib.get_close_matches(name, METRIC_NAMES, n=1, cutoff=0.6)
    return hit[0] if hit else None


def _summarise(rows):
    vals = [v for _, v in rows]
    base = sum(vals[:30]) / 30
    recent = sum(vals[-10:]) / 10
    changed = next((t for t, v in rows if base and abs(v - base) > max(abs(base), 1) * 0.5), None)
    return {"baseline_avg": round(base, 1), "last_10m_avg": round(recent, 1), "max": max(vals),
            "changed_at": changed[11:16] if changed else None}


def get_metrics_v2(db, ctx, service=None, metric=None):
    s = _service(service, strict=False)
    out = {"service": s, "window": "last 60 min, 1 point/min, summarised"}
    wanted = _metric(metric) if metric else None
    if metric and not wanted:
        out["note"] = f"'{metric}' is not a metric. Showing every metric {s} reports."
    names = [wanted] if wanted else METRIC_NAMES
    out["metrics"] = {}
    for m in names:
        rows = db.execute("select ts, value from metrics where service=? and metric=? order by ts", [s, m]).fetchall()
        if rows:
            out["metrics"][m] = _summarise(rows)
    if not out["metrics"]:
        out["note"] = f"{s} does not report {wanted}. It reports: " + ", ".join(
            r[0] for r in db.execute("select distinct metric from metrics where service=?", [s]))
    return out


def list_deploys_v2(db, ctx, service=None):
    q, args = "select id, service, ts, summary from deploys", []
    if service:
        q += " where service=?"; args.append(_service(service, strict=False))
    rows = [dict(zip(["deploy_id", "service", "deployed_at", "summary"], r)) for r in db.execute(q + " order by ts desc", args)]
    return {"deploys": rows, "note": None if rows else "no deploys or config changes in the last 6h for this filter"}


def get_runbook_v2(db, ctx, topic=None):
    topic = str(topic or "").lower()
    hits = [k for k in RUNBOOKS if k in topic] or difflib.get_close_matches(topic, list(RUNBOOKS), n=1, cutoff=0.5)
    if not hits:
        raise ToolError(f"no runbook matches '{topic}'. Topics: {', '.join(RUNBOOKS)}")
    return {k: RUNBOOKS[k] for k in hits}


def submit_diagnosis_v2(db, ctx, root_cause_service=None, cause=None, deploy_id=None, recommended_action=None):
    missing = [k for k, v in [("root_cause_service", root_cause_service), ("cause", cause)] if not v]
    if missing:
        raise ToolError(f"missing required argument(s): {', '.join(missing)}. "
                        "Call submit_diagnosis again with root_cause_service, cause, deploy_id, recommended_action.")
    if root_cause_service not in SERVICES:
        raise ToolError(f"root_cause_service must be one of: {', '.join(SERVICES)}")
    looked = {c for c in ctx.get("called", []) if c in ("search_logs", "get_metrics", "list_deploys")}
    if "search_logs" not in looked or "list_deploys" not in looked:
        raise ToolError("not enough evidence yet. Before submitting, call search_logs on the suspected "
                        "root-cause service and call list_deploys.")
    dep = str(deploy_id or "none").strip()
    known = {r[0] for r in db.execute("select id from deploys")}
    if dep != "none" and dep not in known:
        raise ToolError(f"deploy_id '{dep}' does not exist. Use one of {sorted(known)} or \"none\".")
    return {"accepted": True}


SVC = {"type": "string", "enum": list(SERVICES)}
SCHEMAS_V2 = [
    _fn("list_services", "List every service with the services it depends on.", {}, []),
    _fn("get_dependencies", "What a service depends on (depends_on) and who calls it (used_by).", {"service": SVC}, ["service"]),
    _fn("search_logs", "Summarise a service's logs from the last 2h, grouped by message pattern with counts. "
        "With no arguments other than service it returns the most frequent ERROR and WARN patterns, which is usually what you want.",
        {"service": SVC, "level": {"type": "string", "enum": ["ERROR", "WARN", "INFO", "DEBUG"]},
         "contains": {"type": "string", "description": "optional exact substring of the log message"},
         "limit": {"type": "integer", "description": "max patterns, default 8"}}, ["service"]),
    _fn("get_metrics", "Summarise the last hour of a service's metrics (baseline vs last 10 minutes, and when it changed). "
        "Omit metric to get every metric the service reports.",
        {"service": SVC, "metric": {"type": "string", "enum": METRIC_NAMES}}, ["service"]),
    _fn("list_deploys", "Deploys and config changes in the last 6h, newest first. Omit service to see all of them.",
        {"service": SVC}, []),
    _fn("get_runbook", "Read a runbook.", {"topic": {"type": "string", "enum": list(RUNBOOKS)}}, ["topic"]),
    _fn("submit_diagnosis", "Submit the final diagnosis. Only call this after you have read logs and checked deploys.",
        {"root_cause_service": SVC,
         "cause": {"type": "string", "description": "one sentence, quoting the log line or metric that proves it"},
         "deploy_id": {"type": "string", "description": 'id of the deploy/config change on the root-cause service that caused it, e.g. "d-1234", or "none"'},
         "recommended_action": {"type": "string"}},
        ["root_cause_service", "cause", "deploy_id"]),
]
IMPL_V2: dict[str, Callable] = {
    "list_services": lambda db, ctx: list_services(db),
    "get_dependencies": lambda db, ctx, service=None: {**get_dependencies(db, _service(service, strict=False))},
    "search_logs": search_logs_v2, "get_metrics": get_metrics_v2, "list_deploys": list_deploys_v2,
    "get_runbook": get_runbook_v2, "submit_diagnosis": submit_diagnosis_v2,
}

IMPL_V3 = {**IMPL_V2, "search_logs": search_logs_v3, "list_deploys": list_deploys_v3}

TOOLSETS: dict[str, tuple[list, dict]] = {"v1": (SCHEMAS_V1, IMPL_V1), "v2": (SCHEMAS_V2, IMPL_V2),
                                          "v3": (SCHEMAS_V2, IMPL_V3)}


def run_tool(toolset: str, db: sqlite3.Connection, name: str, arguments: dict, ctx: dict | None = None) -> Any:
    schemas, impl = TOOLSETS[toolset]
    ctx = ctx if ctx is not None else {}
    if name not in impl:
        raise ToolError(f"unknown tool '{name}'. Available tools: {', '.join(impl)}")
    if not isinstance(arguments, dict):
        raise ToolError("arguments must be a JSON object")
    if toolset == "v1":
        return impl[name](db, **arguments)
    # v2: unknown argument names are an error the model can read, not something to ignore
    props = next(s for s in schemas if s["function"]["name"] == name)["function"]["parameters"]["properties"]
    unknown = [k for k in arguments if k not in props]
    if unknown:
        raise ToolError(f"unknown argument(s) {unknown} for {name}. Valid arguments: {list(props) or 'none'}")
    result = impl[name](db, ctx, **arguments)
    ctx.setdefault("called", []).append(name)
    return result


def to_text(result: Any) -> str:
    return result if isinstance(result, str) else json.dumps(result, separators=(",", ":"))
