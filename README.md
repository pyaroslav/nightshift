# Night Shift

An on-call triage agent that runs entirely on local open-weight models (Ollama), traced end to end with
[Sentry Agent Tracing](https://docs.sentry.io/product/agents/). Built for the DEV x Sentry Agent Tracing Challenge.

![Two model calls from one Sentry trace: 495 input tokens, then 310](figures/hero-495-310.png?v=2)

![Summary of the finding](demo/nightshift-teaser.gif)

Full narrated walkthrough (2 min 27 s): [demo/nightshift-walkthrough.mp4](demo/nightshift-walkthrough.mp4)

| | |
|---|---|
| ![Architecture](figures/architecture.png?v=2) | ![Correct diagnoses by version](figures/correct-by-version.png?v=2) |
| ![Tool errors in Sentry, before and after](figures/tools-before-after.png?v=2) | ![Input tokens per model call](figures/token-drop.png?v=2) |

`python make_figures.py` redraws every chart from `results/*.jsonl` and builds the composite figures;
`python demo/build_video.py` cuts the walkthrough GIF and video. Both need `matplotlib`, `pillow`, `graphviz`,
`agg` and `ffmpeg` on the system Python.

- `screenshots/sharp/` holds the Sentry views used in the write-up: full-resolution captures, cropped to the
  panel that matters. `screenshots/*.jpg` and `screenshots/crop/` are the earlier full-window captures.
- The video is narrated when `PIPER_VOICE` points at a [Piper](https://github.com/OHF-Voice/piper1-gpl) voice
  model, for example `PIPER_VOICE=voices/en_US-norman-medium.onnx python demo/build_video.py`. The narration
  text is in `demo/build_video.py`. The published video uses the `en_US-norman-medium` voice from the Piper voices collection (its model card states public domain).


An alert fires. Night Shift walks the service dependency graph, reads logs, metrics and deploys through seven
tools, and submits a root-cause diagnosis. Every incident is synthetic and has a ground-truth answer, so each
traced run is also scored right or wrong.

The same harness runs four models (`llama3.2:3b`, `qwen3:8b`, `gemma4:e4b`, `mistral-small3.2`). There is no
agent framework: the loop is one 225-line file, and every span is created by hand with Sentry's `gen_ai.*`
conventions, because Ollama is not one of the SDK's auto-instrumented providers.

## What is traced

| Span | `sentry.op` | Where | Notable attributes |
|---|---|---|---|
| agent run (one per user turn, one trace each) | `gen_ai.invoke_agent` | `nightshift/agent.py` | agent name, model, input/output messages, stop reason, steps |
| model call | `gen_ai.chat` | `nightshift/llm.py` | `gen_ai.usage.*` tokens, tokens/s, Ollama load/prompt/eval ms, **`gen_ai.cost.*` from measured GPU energy** |
| tool call | `gen_ai.execute_tool` | `nightshift/agent.py` | tool name, arguments, result, result size, error status and message |
| model load | `nightshift.model_load` | `nightshift/llm.py` | cold-start time, kept out of the agent run |

All turns of one incident share a `gen_ai.conversation.id`, so they appear as one conversation in Sentry.
Runs are tagged with `release = nightshift@0.1.0+<variant>` so each round of fixes can be compared with the last.

### Cost for a model with no price list

Sentry prices tokens from public price lists, so a local model costs $0. `nightshift/power.py` samples GPU power
draw with `nvidia-smi` every 100 ms, integrates it over each model call, and converts joules to dollars with
`NIGHTSHIFT_USD_PER_KWH` (default 0.17). That figure is written to `gen_ai.cost.total_tokens`, which Sentry keeps
instead of its own estimate. It is GPU draw only, so it is a lower bound on the real cost.

## Run it

Requires [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) and an NVIDIA GPU for the power numbers
(without one, cost attributes are simply omitted).

```bash
ollama pull qwen3:8b            # plus llama3.2:3b gemma4:e4b mistral-small3.2 for the full comparison
cp .env.example .env            # paste your Sentry DSN
set -a; . ./.env; set +a

uv run python demo.py --scenario bad-deploy --model qwen3:8b --variant fixed-r3 \
    --ask "Write a two-sentence status page update for customers."
uv run python demo.py --scenario cert-expiry --interactive     # keep chatting after the diagnosis

./run_all.sh                    # every variant, every model, every scenario
uv run python report.py         # the tables in the write-up, from runs/*.jsonl (my output: results/report.md)
```

No DSN? Everything still runs, and every span is written to `runs/spans.jsonl` so you can read exactly what
would be sent.

## Layout

```
nightshift/world.py      synthetic incidents (SQLite), ground truth, scoring
nightshift/tools.py      the tools: v1 (baseline), v2 and v3 (after reading the traces)
nightshift/llm.py        one Ollama call = one gen_ai.chat span
nightshift/agent.py      the loop, the variants, invoke_agent and execute_tool spans
nightshift/power.py      GPU power sampling -> energy -> cost
nightshift/telemetry.py  sentry_sdk.init and the local span dump
run_eval.py  demo.py  report.py  run_all.sh
check_templates.py       do the models still see their tools after a tool result?
```

## Variants

| Variant | What changed | Why (what the traces showed) |
|---|---|---|
| `baseline` | first version | |
| `fixed` | v2 tools, procedure in the prompt, a nudge instead of a silent stop | empty tool results, guessed argument names, 41k-character results, first-step guesses |
| `fixed-tools-only` | the v2 tools and the nudge with the original prompt | ablation: separates tool fixes from prompt fixes |
| `fixed-r2` | new-pattern hints in `search_logs`, automatic detection of dropped tool definitions | every model filtered to `ERROR` and missed the decisive `WARN`; input tokens fell while history grew |
| `fixed-r3` | identical repeated calls answered with a short reminder | the smallest model repeated the same call |
| `fixed-r3-nothink` | `think=false` | to measure what reasoning tokens buy |

Six scenarios were used while fixing. Two more (`redis-client-leak`, `payments-timeout-config`) were never used
for tuning and are only run as a held-out check.

## Limits

Eight synthetic incidents, one seed, temperature 0, one machine. The numbers show which changes mattered for this
agent. They are not a benchmark of the models.

## Licence

MIT

## Monitoring the token drop

Every `gen_ai.chat` span carries `nightshift.tools_dropped` (true when a model call after a tool result has fewer
input tokens than the call before it) and `nightshift.input_tokens_delta`. In Sentry:

- **Explore → Traces**, query `nightshift.tools_dropped:true`, group by `release`, shows which version of the agent
  still loses its tools.
- **Monitors → Metric**, dataset Spans, `count(spans)` where `nightshift.tools_dropped:true`, threshold above 0 in
  5 minutes, turns the finding into an issue the next time a chat template does this.

## Checking a template before it ships

The monitor catches the drop in production. `check_templates.py` catches it beforehand, for any model you are about
to use. (Suggested by two readers of the write-up.) Ollama has no endpoint that returns the rendered prompt, so the
check sends the same conversation with and without the tool definitions and compares the prompt token counts the
server reports:

```
$ uv run python check_templates.py
model              prompt   with tools  without difference  tools rendered
llama3.2:3b        first           850       54        796  yes
llama3.2:3b        raw             119       88         31  NO (the harness re-sends)
llama3.2:3b        harness         897      101        796  yes
qwen3:8b           first           832       51        781  yes
qwen3:8b           raw             871       90        781  yes
qwen3:8b           harness         884      103        781  yes
gemma4:e4b         first           961       44        917  yes
gemma4:e4b         raw             993       76        917  yes
gemma4:e4b         harness        1011       94        917  yes
mistral-small3.2   first           824       35        789  yes
mistral-small3.2   raw              62       62          0  NO (the harness re-sends)
mistral-small3.2   harness         861       72        789  yes
```

`first` is the opening prompt, `raw` is what a plain agent loop sends after the first tool result, and `harness` is
what Night Shift sends (the one-line user message re-sent). The exit code is 1 if the tools are missing from `first`
or `harness`. Try another model with `--models <name>`.
