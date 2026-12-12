#!/usr/bin/env bash
# Reproduce every run in the write-up. Needs SENTRY_DSN in .env and the four Ollama models pulled.
set -a; . ./.env; set +a
export NIGHTSHIFT_ENV=${NIGHTSHIFT_ENV:-bench}
# temperature is 0, but repeat runs still differ slightly on a GPU, so everything runs 3 times
mkdir -p runs/logs
for v in baseline fixed-tools-only fixed fixed-r2 fixed-r3; do
  NIGHTSHIFT_SPAN_DUMP=runs/spans-$v.jsonl uv run python run_eval.py --variant $v --reps ${REPS:-3} > runs/logs/$v.log 2>&1
done
for v in baseline fixed-r3; do
  NIGHTSHIFT_SPAN_DUMP=runs/spans-heldout-$v.jsonl uv run python run_eval.py --variant $v --held-out --reps ${REPS:-3} --results-suffix=-heldout > runs/logs/heldout-$v.log 2>&1
done
# rounds 4 and 5 on the tuned incidents, then four versions on the blind-written incidents
NIGHTSHIFT_SPAN_DUMP=runs/spans-fixed-r5.jsonl uv run python run_eval.py --variant fixed-r5 --reps ${REPS:-3} > runs/logs/fixed-r5.log 2>&1
for v in baseline fixed-r3 fixed-r4 fixed-r5; do
  NIGHTSHIFT_SPAN_DUMP=runs/spans-fresh-$v.jsonl uv run python run_eval.py --variant $v --fresh --reps ${REPS:-3} --results-suffix=-fresh > runs/logs/fresh-$v.log 2>&1
done
# round 4: one more prompt rule, on the tuned incidents and on the held-out ones
NIGHTSHIFT_SPAN_DUMP=runs/spans-fixed-r4.jsonl uv run python run_eval.py --variant fixed-r4 --reps ${REPS:-3} > runs/logs/fixed-r4.log 2>&1
NIGHTSHIFT_SPAN_DUMP=runs/spans-heldout-fixed-r4.jsonl uv run python run_eval.py --variant fixed-r4 --held-out --reps ${REPS:-3} --results-suffix=-heldout > runs/logs/heldout-fixed-r4.log 2>&1
NIGHTSHIFT_SPAN_DUMP=runs/spans-fixed-r3-nothink.jsonl uv run python run_eval.py --variant fixed-r3-nothink --reps ${REPS:-3} --models qwen3:8b gemma4:e4b > runs/logs/nothink.log 2>&1
# one more pass per version in its own environment, for the tools_dropped monitor and chart
for v in baseline fixed fixed-r3; do
  NIGHTSHIFT_ENV=monitor NIGHTSHIFT_SPAN_DUMP=runs/spans-monitor-$v.jsonl uv run python run_eval.py --variant $v --reps 1 --results-suffix=-monitor > runs/logs/monitor-$v.log 2>&1
done
