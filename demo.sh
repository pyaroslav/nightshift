#!/usr/bin/env bash
# The demo recording: one incident before and after the fixes, a follow-up question, then a second incident.
set -a; . ./.env; set +a
export NIGHTSHIFT_ENV=demo COLUMNS=110
say() { printf '\n\033[1;36m$ %s\033[0m\n' "$*"; sleep 1.5; }
say "uv run python demo.py --scenario bad-deploy --model mistral-small3.2 --variant baseline"
uv run python demo.py --scenario bad-deploy --model mistral-small3.2:latest --variant baseline
sleep 5
say "uv run python demo.py --scenario bad-deploy --model mistral-small3.2 --variant fixed-r3 --ask '...status page update...'"
uv run python demo.py --scenario bad-deploy --model mistral-small3.2:latest --variant fixed-r3 \
  --ask "Write a two-sentence status page update for customers. Do not name internal services."
sleep 5
say "uv run python demo.py --scenario cert-expiry --model gemma4:e4b --variant fixed-r3-nothink"
uv run python demo.py --scenario cert-expiry --model gemma4:e4b --variant fixed-r3-nothink
sleep 5
