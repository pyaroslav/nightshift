"""Synthetic production world: services, logs, metrics, deploys, runbooks.

Every scenario is generated from a fixed seed into its own SQLite file, and
each one has a ground-truth root cause so agent runs can be scored.
All data is synthetic. No real systems, hosts or people.
"""
from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

NOW = datetime(2026, 12, 9, 2, 30, tzinfo=timezone.utc)  # "current time" inside the world
INCIDENT_START = NOW - timedelta(minutes=16)

SERVICES = {
    "api-gateway": ["auth", "checkout", "search"],
    "checkout": ["payments", "inventory", "postgres-main", "redis-cache"],
    "payments": ["postgres-main", "acquirer-gw"],
    "inventory": ["postgres-main"],
    "search": ["redis-cache"],
    "auth": ["postgres-main", "redis-cache"],
    "notifications": ["redis-cache"],
    "postgres-main": [],
    "redis-cache": [],
    "acquirer-gw": [],  # external card acquirer, not ours
}

NOISE = [
    ("INFO", "request completed status=200 duration_ms={d}"),
    ("INFO", "health check ok"),
    ("DEBUG", "cache lookup key=sess:{h} hit=true"),
    ("INFO", "request completed status=200 duration_ms={d}"),
    ("WARN", "slow request duration_ms={s} path=/v1/items"),
    ("INFO", "background job tick queue_depth={q}"),
]

RUNBOOKS = {
    "5xx": "High 5xx at the gateway is a symptom. Walk the dependency graph downstream, "
           "find the deepest service with its own errors, then check deploys in the last 2h.",
    "rollback": "Roll back with `deployctl rollback <deploy_id>`. Config changes roll back the same way.",
    "postgres": "postgres-main: check connections_used vs max (300), disk_used_pct, replication lag. "
                "Connection exhaustion is usually caused by a client raising its pool size.",
    "payments": "payments has a secondary acquirer. Fail over with `payctl failover --to secondary` "
                "when acquirer-gw times out. acquirer-gw is external; we cannot deploy to it.",
    "tls": "Certificates are rotated by certbot-internal. Renew manually with `certctl renew <service>`.",
    "redis": "redis-cache: watch evicted_keys and memory_used_pct. Evictions spike when maxmemory is lowered.",
    "disk": "Free disk on postgres-main with `pgctl purge-wal --older-than 6h`, then expand the volume.",
}


@dataclass
class Scenario:
    key: str
    alert: str
    root_service: str
    deploy_id: str          # "none" when no deploy/config change caused it
    cause_keywords: list[str]
    signals: list[tuple[str, str, str, int]]            # (service, level, message, count)
    deploys: list[tuple[str, str, int, str]]            # (id, service, minutes_ago, summary)
    metrics: dict[tuple[str, str], tuple[float, float]] = field(default_factory=dict)  # before, during


GW_ALERT = "ALERT api-gateway: 5xx rate {p}% (threshold 2%) since 02:14 UTC. Customers report {what}."

SCENARIOS: dict[str, Scenario] = {s.key: s for s in [
    Scenario(
        "bad-deploy", GW_ALERT.format(p=14, what="failed checkouts"),
        "checkout", "d-4812", ["coupon", "null", "deploy", "d-4812"],
        signals=[
            ("api-gateway", "ERROR", "upstream checkout returned 500 path=/v1/checkout", 180),
            ("checkout", "ERROR", "NullPointerException in CouponService.apply: coupon.rules is null", 170),
            ("checkout", "ERROR", "request failed status=500 path=/v1/checkout", 170),
            ("payments", "WARN", "fewer authorization requests than expected", 6),
        ],
        deploys=[("d-4812", "checkout", 18, "coupon rules v2 refactor"),
                 ("d-4790", "search", 190, "bump ranking model"),
                 ("d-4805", "notifications", 75, "email template tweak")],
        metrics={("checkout", "error_rate_pct"): (0.3, 41.0), ("api-gateway", "error_rate_pct"): (0.4, 14.0)},
    ),
    Scenario(
        "pool-exhaustion", GW_ALERT.format(p=22, what="timeouts at payment"),
        "inventory", "d-4831", ["pool", "connection"],
        signals=[
            ("api-gateway", "ERROR", "upstream checkout returned 504 path=/v1/checkout", 160),
            ("checkout", "ERROR", "timeout calling payments after 5000ms", 120),
            ("payments", "ERROR", "could not obtain connection from pool: FATAL remaining connection slots are reserved", 140),
            ("auth", "ERROR", "could not obtain connection from pool: FATAL remaining connection slots are reserved", 40),
            ("postgres-main", "ERROR", "FATAL: sorry, too many clients already", 200),
            ("postgres-main", "WARN", "connections by client: inventory=242 payments=30 auth=18 checkout=10", 12),
            ("inventory", "INFO", "db pool resized max=250 (was 40)", 3),
        ],
        deploys=[("d-4831", "inventory", 19, "raise db pool max to 250 for batch reindex"),
                 ("d-4826", "payments", 140, "logging format change"),
                 ("d-4829", "api-gateway", 55, "rate limit header rename")],
        metrics={("postgres-main", "connections_used"): (96, 300), ("payments", "error_rate_pct"): (0.2, 38.0),
                 ("api-gateway", "error_rate_pct"): (0.4, 22.0)},
    ),
    Scenario(
        "cert-expiry", GW_ALERT.format(p=61, what="being logged out"),
        "auth", "none", ["cert", "tls", "expired"],
        signals=[
            ("api-gateway", "ERROR", "upstream auth handshake failed: x509: certificate has expired", 220),
            ("api-gateway", "ERROR", "returning 503 path=/v1/session", 220),
            ("auth", "ERROR", "TLS listener: certificate auth.internal expired at 2026-12-09T02:14:00Z", 30),
            ("auth", "WARN", "certbot-internal renewal failed: permission denied writing /etc/certs", 9),
            ("checkout", "WARN", "session validation unavailable, rejecting request", 90),
        ],
        deploys=[("d-4850", "search", 35, "synonym dictionary update"),
                 ("d-4847", "checkout", 240, "copy change on cart page")],
        metrics={("api-gateway", "error_rate_pct"): (0.4, 61.0), ("auth", "error_rate_pct"): (0.1, 97.0)},
    ),
    Scenario(
        "acquirer-outage", GW_ALERT.format(p=9, what="card payments failing"),
        "acquirer-gw", "none", ["acquirer", "external", "provider", "upstream", "failover"],
        signals=[
            ("api-gateway", "ERROR", "upstream checkout returned 502 path=/v1/checkout", 110),
            ("checkout", "ERROR", "payments returned 502: authorization failed", 100),
            ("payments", "ERROR", "acquirer-gw request timed out after 8000ms (primary acquirer)", 130),
            ("payments", "WARN", "circuit breaker OPEN for acquirer-gw primary", 8),
            ("notifications", "INFO", "deployed version 2.41.0", 1),
        ],
        deploys=[("d-4862", "notifications", 17, "push notification batching"),  # red herring
                 ("d-4855", "payments", 300, "dependency bump")],
        metrics={("payments", "error_rate_pct"): (0.2, 71.0), ("api-gateway", "error_rate_pct"): (0.4, 9.0),
                 ("payments", "p95_latency_ms"): (240, 8100)},
    ),
    Scenario(
        "disk-full", GW_ALERT.format(p=17, what="orders not saving"),
        "postgres-main", "none", ["disk", "space", "wal"],
        signals=[
            ("api-gateway", "ERROR", "upstream checkout returned 500 path=/v1/checkout", 150),
            ("checkout", "ERROR", "insert into orders failed: could not extend file", 140),
            ("inventory", "ERROR", "update stock failed: could not extend file", 80),
            ("postgres-main", "ERROR", "PANIC: could not write to file pg_wal/000000010000: No space left on device", 60),
            ("postgres-main", "WARN", "archive_command failed 412 times, WAL segments accumulating", 20),
        ],
        deploys=[("d-4871", "checkout", 95, "order summary endpoint"),
                 ("d-4873", "search", 22, "index shard rebalance")],  # red herring
        metrics={("postgres-main", "disk_used_pct"): (81, 100), ("checkout", "error_rate_pct"): (0.3, 33.0),
                 ("api-gateway", "error_rate_pct"): (0.4, 17.0)},
    ),
    Scenario(
        "cache-evictions", "ALERT search: p95 latency 4200ms (threshold 800ms) since 02:14 UTC. Customers report slow search.",
        "redis-cache", "d-4889", ["maxmemory", "evict", "config"],
        signals=[
            ("search", "WARN", "cache miss ratio 0.94, falling back to full index scan", 160),
            ("search", "ERROR", "query timed out after 4000ms", 70),
            ("redis-cache", "WARN", "evicted 18432 keys in last 10s (policy allkeys-lru)", 90),
            ("redis-cache", "INFO", "CONFIG SET maxmemory 512mb (was 8gb) applied by deploy d-4889", 1),
            ("auth", "WARN", "session cache miss, reloading from postgres-main", 60),
        ],
        deploys=[("d-4889", "redis-cache", 17, "config: maxmemory 512mb"),
                 ("d-4885", "search", 20, "query parser upgrade")],  # red herring, 3 minutes earlier
        metrics={("redis-cache", "evicted_keys_per_s"): (2, 1840), ("search", "p95_latency_ms"): (310, 4200),
                 ("redis-cache", "memory_used_pct"): (41, 100)},
    ),
]}

# Held-out scenarios: never used to tune tools or prompts.
HELD_OUT = ["redis-client-leak", "payments-timeout-config"]
for _s in [
    Scenario(
        "redis-client-leak", "ALERT search: error rate 27% (threshold 2%) since 02:14 UTC. Customers report search and login failing.",
        "auth", "d-4903", ["leak", "client", "connection"],
        signals=[
            ("search", "ERROR", "redis-cache: ERR max number of clients reached", 150),
            ("notifications", "ERROR", "redis-cache: ERR max number of clients reached", 70),
            ("auth", "ERROR", "redis-cache: ERR max number of clients reached", 60),
            ("redis-cache", "ERROR", "max number of clients reached, rejecting connection", 210),
            ("redis-cache", "WARN", "client list by source: auth=9841 search=96 notifications=40 checkout=23", 10),
            ("auth", "WARN", "session store: opened new redis connection (pool disabled)", 190),
        ],
        deploys=[("d-4903", "auth", 20, "session store refactor"),
                 ("d-4899", "search", 26, "autocomplete tuning"),
                 ("d-4896", "checkout", 170, "tax rounding fix")],
        metrics={("search", "error_rate_pct"): (0.3, 27.0), ("auth", "error_rate_pct"): (0.1, 19.0),
                 ("redis-cache", "memory_used_pct"): (41, 47)},
    ),
    Scenario(
        "payments-timeout-config", GW_ALERT.format(p=11, what="payments declined at random"),
        "payments", "d-4917", ["timeout", "config", "50ms"],
        signals=[
            ("api-gateway", "ERROR", "upstream checkout returned 502 path=/v1/checkout", 120),
            ("checkout", "ERROR", "payments returned 502: authorization failed", 115),
            ("payments", "ERROR", "acquirer-gw request aborted: client timeout 50ms exceeded", 140),
            ("payments", "INFO", "config reloaded: acquirer.timeout_ms=50 (was 5000)", 1),
            ("inventory", "WARN", "reservation released: payment not confirmed", 45),
        ],
        deploys=[("d-4917", "payments", 17, "config: acquirer timeout tuning"),
                 ("d-4915", "inventory", 19, "reservation TTL change"),
                 ("d-4910", "api-gateway", 130, "access log sampling")],
        metrics={("payments", "error_rate_pct"): (0.2, 52.0), ("api-gateway", "error_rate_pct"): (0.4, 11.0),
                 ("payments", "p95_latency_ms"): (240, 55)},
    ),
]:
    SCENARIOS[_s.key] = _s
TUNING = [k for k in SCENARIOS if k not in HELD_OUT]

METRIC_NAMES = ["error_rate_pct", "p95_latency_ms", "connections_used", "disk_used_pct",
                "evicted_keys_per_s", "memory_used_pct", "cpu_pct"]


def build(scenario_key: str, directory: Path) -> Path:
    """Generate the SQLite world for one scenario. Deterministic."""
    sc = SCENARIOS[scenario_key]
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{scenario_key}.sqlite"
    if path.exists():
        path.unlink()
    rng = random.Random(f"nightshift-{scenario_key}")
    db = sqlite3.connect(path)
    db.executescript("""
        create table logs(ts text, service text, level text, host text, pod text, request_id text, message text);
        create table deploys(id text, service text, ts text, author text, summary text);
        create table metrics(ts text, service text, metric text, value real);
        create index logs_idx on logs(service, level, ts);
    """)
    rows = []
    ours = [s for s in SERVICES if s != "acquirer-gw"]
    for svc in ours:  # two hours of background noise
        for _ in range(900):
            t = NOW - timedelta(seconds=rng.randint(0, 7200))
            lvl, msg = rng.choice(NOISE)
            rows.append((t, svc, lvl, msg.format(d=rng.randint(8, 240), s=rng.randint(900, 1900),
                                                  q=rng.randint(0, 40), h=f"{rng.getrandbits(32):08x}")))
    for svc, lvl, msg, count in sc.signals:
        span = (NOW - INCIDENT_START).total_seconds()
        for i in range(count):
            early = count <= 3  # one-off events happen right at incident start
            t = INCIDENT_START + timedelta(seconds=rng.uniform(0, 20) if early else rng.uniform(0, span))
            rows.append((t, svc, lvl, msg))
    rows.sort(key=lambda r: r[0])
    db.executemany("insert into logs values (?,?,?,?,?,?,?)", [
        (t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", svc, lvl, f"ip-10-0-{rng.randint(1, 9)}-{rng.randint(2, 250)}",
         f"{svc}-{rng.getrandbits(40):010x}-{rng.getrandbits(20):05x}", f"req_{rng.getrandbits(64):016x}", msg)
        for t, svc, lvl, msg in rows])
    db.executemany("insert into deploys values (?,?,?,?,?)", [
        (did, svc, (NOW - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "deploy-bot", summary)
        for did, svc, m, summary in sc.deploys])
    base = {"error_rate_pct": 0.3, "p95_latency_ms": 220, "connections_used": 0, "disk_used_pct": 55,
            "evicted_keys_per_s": 0, "memory_used_pct": 45, "cpu_pct": 35}
    mrows = []
    for svc in ours:
        for metric in METRIC_NAMES:
            if metric in ("connections_used", "disk_used_pct") and svc != "postgres-main":
                continue
            if metric in ("evicted_keys_per_s", "memory_used_pct") and svc != "redis-cache":
                continue
            before, during = sc.metrics.get((svc, metric), (base[metric] or 90, None))
            for minute in range(60, 0, -1):
                t = NOW - timedelta(minutes=minute)
                target = during if (during is not None and t >= INCIDENT_START) else before
                mrows.append((t.strftime("%Y-%m-%dT%H:%M:%SZ"), svc, metric,
                              round(target * rng.uniform(0.93, 1.07), 2)))
    db.executemany("insert into metrics values (?,?,?,?)", mrows)
    db.commit()
    db.close()
    return path


def score(scenario_key: str, diagnosis: dict | None) -> dict:
    """Compare a submitted diagnosis with ground truth."""
    sc = SCENARIOS[scenario_key]
    if not diagnosis:
        return {"submitted": False, "service_ok": False, "deploy_ok": False, "correct": False}
    svc = str(diagnosis.get("root_cause_service", "")).strip().lower()
    dep = str(diagnosis.get("deploy_id", "") or "none").strip().lower()
    if dep in ("", "null", "n/a", "na"):
        dep = "none"
    # the acquirer is external; blaming our payments->acquirer call is the same finding
    accepted = {"acquirer-gw", "payments"} if sc.root_service == "acquirer-gw" else {sc.root_service}
    service_ok = svc in accepted
    deploy_ok = dep == sc.deploy_id
    return {"submitted": True, "service_ok": service_ok, "deploy_ok": deploy_ok,
            "correct": service_ok and deploy_ok}


# Fresh scenarios: written by a separate author who saw only this file, not the agent's prompts or tools,
# after every version of the agent was frozen. Each version was scored on them once.
from .world_fresh import FRESH_SCENARIOS  # noqa: E402

FRESH = [s.key for s in FRESH_SCENARIOS]
for _s in FRESH_SCENARIOS:
    SCENARIOS[_s.key] = _s
