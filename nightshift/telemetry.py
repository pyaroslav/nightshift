"""Sentry setup. Reads SENTRY_DSN from the environment.

Without a DSN the SDK still creates spans, and every finished span is appended
to runs/spans.jsonl, which is how I checked the gen_ai attributes before
anything was sent.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from . import __version__

SPAN_DUMP = Path(os.environ.get("NIGHTSHIFT_SPAN_DUMP", "runs/spans.jsonl"))


def _dump(span, hint=None):
    try:
        SPAN_DUMP.parent.mkdir(parents=True, exist_ok=True)
        with SPAN_DUMP.open("a") as f:
            f.write(json.dumps(span, default=str) + "\n")
    except Exception:
        pass
    return span


def init(variant: str) -> bool:
    dsn = os.environ.get("SENTRY_DSN", "")
    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=1.0,                       # trace every agent run
        release=f"nightshift@{__version__}+{variant}",  # baseline vs fixed runs filter apart
        environment=os.environ.get("NIGHTSHIFT_ENV", "eval"),
        server_name="nightshift-box",
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},  # all inputs are synthetic
        before_send_span=_dump,
        integrations=[LoggingIntegration(level=logging.WARNING)],  # tool failures as logs, linked to the trace
        _experiments={"agent_setup_complete": True},
    )
    return bool(dsn)


def flush():
    sentry_sdk.flush(timeout=10)
