"""Build every figure in the post from the run data and the raw Sentry screenshots.

    python make_figures.py          # needs matplotlib, pillow and graphviz (dot)

Charts read results/*.jsonl. The token chart also needs runs/spans-*.jsonl (git-ignored,
recreated by ./run_all.sh); it is skipped when those are missing.
"""
import collections
import glob
import json
import os
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

OUT = "figures"
os.makedirs(OUT, exist_ok=True)
os.makedirs("screenshots/crop", exist_ok=True)

INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
MODELS = ["qwen3:8b", "gemma4:e4b", "mistral-small3.2:latest", "llama3.2:3b"]
LABEL = {"qwen3:8b": "qwen3:8b", "gemma4:e4b": "gemma4:e4b",
         "mistral-small3.2:latest": "mistral-small3.2", "llama3.2:3b": "llama3.2:3b"}
COLOR = dict(zip(MODELS, ["#257de0", "#f47230", "#00b894", "#f2a600"]))
RED = "#dc3c3d"

for f in font_manager.findSystemFonts():
    if "Inter" in os.path.basename(f):
        font_manager.fontManager.addfont(f)
plt.rcParams.update({
    "font.family": ["Inter", "DejaVu Sans"], "font.size": 13, "text.color": INK,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.dpi": 200,
    "axes.titlesize": 15, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


def rows(variant):
    return [json.loads(l) for l in open(f"results/results-{variant}.jsonl")]


def turn1(variant):
    return [r for r in rows(variant) if r["turn"] == 1]


def save(fig, name):
    fig.savefig(f"{OUT}/{name}", bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print("wrote", f"{OUT}/{name}")


# 1. correct investigations by version, stacked by model ------------------------------
def fig_correct():
    versions = [("baseline", "baseline"), ("fixed-tools-only", "new tools,\noriginal prompt"),
                ("fixed", "round 1\n(tools + prompt)"), ("fixed-r2", "round 2"), ("fixed-r3", "round 3")]
    fig, ax = plt.subplots(figsize=(9.5, 5))
    for i, (v, _) in enumerate(versions):
        c = collections.Counter()
        for r in turn1(v):
            c[r["model"]] += r["correct"]
        bottom = 0
        for m in MODELS:
            if c[m]:
                ax.bar(i, c[m], bottom=bottom, width=0.56, color=COLOR[m], edgecolor=SURFACE, linewidth=2)
                if c[m] >= 2:
                    ax.text(i, bottom + c[m] / 2, str(c[m]), ha="center", va="center", color="#0b0b0b" if m == "llama3.2:3b" else "white", fontsize=12, fontweight="bold")
                else:
                    ax.text(i + 0.33, bottom + c[m] / 2, str(c[m]), ha="left", va="center", fontsize=10, color=INK2)
                bottom += c[m]
        ax.text(i, bottom + 1.2, f"{bottom}/72", ha="center", fontweight="bold", fontsize=14)
    ax.set_xticks(range(len(versions)), [l for _, l in versions])
    ax.set_ylim(0, 48)
    ax.set_yticks([0, 12, 24, 36, 48])
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.set_ylabel("correct investigations")
    ax.set_title("Correct diagnoses by version of the agent (of 72: 4 models × 6 incidents × 3 runs)", pad=34)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLOR[m]) for m in MODELS]
    ax.legend(handles, [LABEL[m] + (" (0 in every version)" if m == "llama3.2:3b" else "") for m in MODELS],
              ncol=4, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=11, handlelength=1, columnspacing=1.4)
    save(fig, "correct-by-version.png")


# 2. tokens vs energy per model (baseline): two panels, one axis each -------------------
def fig_tokens_energy():
    R = rows("baseline")
    tok, wh = collections.Counter(), collections.Counter()
    for r in R:
        tok[r["model"]] += r["input_tokens"] + r["output_tokens"]
        wh[r["model"]] += r["joules"] / 3600
    order = ["gemma4:e4b", "qwen3:8b", "mistral-small3.2:latest", "llama3.2:3b"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), sharey=True)
    for ax, data, title, fmt in ((axes[0], tok, "Tokens used", lambda v: f"{v/1e6:.2f}M" if v > 1e5 else f"{v/1e3:.0f}K"),
                                 (axes[1], wh, "GPU energy used", lambda v: f"{v:.1f} Wh")):
        vals = [data[m] for m in order]
        ax.barh(range(4), vals, height=0.56, color=[COLOR[m] for m in order])
        for i, v in enumerate(vals):
            ax.text(v + max(vals) * 0.02, i, fmt(v), va="center", fontweight="bold")
        ax.set_yticks(range(4), [LABEL[m] for m in order])
        ax.invert_yaxis()
        ax.set_xlim(0, max(vals) * 1.25)
        ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
        ax.tick_params(length=0)
        ax.set_title(title, fontsize=13)
    fig.suptitle("Baseline benchmark: the model with the most tokens is not the one that costs the most",
                 x=0.02, ha="left", fontweight="bold", fontsize=15, y=1.06)
    save(fig, "tokens-vs-energy.png")


# 3. input tokens per model call, one Mistral run before and after ---------------------
def chat_tokens(spanfile, trace_id):
    calls = []
    for l in open(spanfile):
        if trace_id not in l:
            continue
        s = json.loads(l)
        a = s["attributes"]
        if s["trace_id"] == trace_id and a.get("sentry.op") == "gen_ai.chat":
            calls.append((s["start_timestamp"], a.get("gen_ai.usage.input_tokens", 0)))
    return [t for _, t in sorted(calls)]


def fig_token_drop():
    if not os.path.exists("runs/spans-baseline.jsonl"):
        print("skip token-drop (no runs/spans-*.jsonl)")
        return
    pick = lambda v: next(r for r in turn1(v) if r["model"].startswith("mistral") and r["scenario"] == "bad-deploy")
    b, f = pick("baseline"), pick("fixed-r3")
    tb = chat_tokens("runs/spans-baseline.jsonl", b["trace_id"])
    tf = chat_tokens("runs/spans-fixed-r3.jsonl", f["trace_id"])
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    ax.plot(range(1, len(tf) + 1), tf, color="#257de0", lw=2.5, marker="o", ms=8, mec=SURFACE, mew=2)
    ax.plot(range(1, len(tb) + 1), tb, color=RED, lw=2.5, marker="o", ms=8, mec=SURFACE, mew=2)
    for i, v in enumerate(tb):
        ax.annotate(str(v), (i + 1, v), textcoords="offset points", xytext=(0, -20), ha="center", fontweight="bold")
    for i in (0, len(tf) - 1):
        ax.annotate(f"{tf[i]:,}", (i + 1, tf[i]), textcoords="offset points", xytext=(0, 10), ha="center", fontweight="bold")
    ax.annotate("fixed agent: the prompt grows\nwith every tool result", (5.2, tf[4] - 330), ha="left", va="top", color=INK, fontsize=12)
    ax.annotate("baseline: the prompt shrinks after the first tool result,\nthen the run ends with no diagnosis",
                (len(tb), tb[-1]), textcoords="offset points", xytext=(16, -6), ha="left", va="center", color=INK, fontsize=12)
    ax.set_xticks(range(1, max(len(tb), len(tf)) + 1))
    ax.set_xlabel("model call within one investigation")
    ax.set_ylabel("input tokens")
    ax.set_ylim(0, max(tf) * 1.18)
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.set_title("Input tokens per model call, mistral-small3.2 on the same incident (bad-deploy)", pad=14)
    save(fig, "token-drop.png")
    print("  baseline", tb, b["trace_id"], "| fixed-r3", tf, f["trace_id"])


# 4. thinking on/off -------------------------------------------------------------------
def fig_thinking():
    on, off = rows("fixed-r3"), rows("fixed-r3-nothink")
    t1 = lambda R: [r for r in R if r["turn"] == 1]
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.4))
    specs = [("Correct (of 18)", lambda R: sum(r["correct"] for r in t1(R)), lambda v: f"{v:.0f}"),
             ("Seconds per investigation", lambda R: sum(r["seconds"] for r in t1(R)) / len(t1(R)), lambda v: f"{v:.1f} s"),
             ("Energy, 18 conversations", lambda R: sum(r["joules"] for r in R) / 3600, lambda v: f"{v:.1f} Wh")]
    ms = ["qwen3:8b", "gemma4:e4b"]
    for ax, (title, fn, fmt) in zip(axes, specs):
        for j, (R, shade) in enumerate(((on, 1.0), (off, 0.45))):
            vals = [fn([r for r in R if r["model"] == m]) for m in ms]
            xs = [i + (j - 0.5) * 0.36 for i in range(2)]
            ax.bar(xs, vals, width=0.32, color=[COLOR[m] for m in ms], alpha=shade)
            for x, v in zip(xs, vals):
                ax.text(x, v, fmt(v), ha="center", va="bottom", fontsize=11, fontweight="bold")
                ax.text(x, 0, "on" if j == 0 else "off", ha="center", va="top", fontsize=10, color=INK2,
                        transform=ax.get_xaxis_transform())
        ax.set_xticks(range(2), ms)
        ax.tick_params(length=0, pad=18)
        ax.set_yticks([])
        ax.spines["bottom"].set_color(GRID)
        ax.margins(y=0.18)
        ax.set_title(title, fontsize=12.5)
    fig.suptitle("Thinking on vs off, fixed agent (round 3)", x=0.02, ha="left", fontweight="bold", fontsize=15, y=1.08)
    save(fig, "thinking-on-off.png")


# 5. architecture / span hierarchy ------------------------------------------------------
DOT = r'''
digraph G {
  rankdir=TB; bgcolor="white"; nodesep=0.5; ranksep=0.55; dpi=170;
  node [shape=box, style="rounded,filled", fontname="Inter", fontsize=13, color="#cfcfcf", fillcolor="#f6f6f6", margin="0.18,0.12"];
  edge [fontname="Inter", fontsize=11, color="#666666", fontcolor="#666666"];
  alert [label="Alert\n\"api-gateway 5xx 14%\""];
  subgraph cluster_agent {
    label="Night Shift agent loop  ·  span: gen_ai.invoke_agent (one trace per turn)"; labelloc=t; fontname="Inter"; fontsize=12; fontcolor="#191919";
    style="rounded"; color="#6a4ce2"; penwidth=2;
    chat [label="model call\nspan: gen_ai.chat\ninput / output tokens, messages,\ntokens per second, cost", fillcolor="#e4edfb"];
    tool [label="tool call\nspan: gen_ai.execute_tool\narguments, result,\nstatus = error on a bad call", fillcolor="#fdebe0"];
    chat -> tool [label="tool call"]; tool -> chat [label="result"];
  }
  ollama [label="Ollama on one RTX 5090\nllama3.2:3b · qwen3:8b\ngemma4:e4b · mistral-small3.2"];
  world [label="Synthetic incident in SQLite\nlogs · metrics · deploys\n+ the known root cause"];
  gpu [label="nvidia-smi power sampler\njoules → USD\n→ gen_ai.cost.total_tokens"];
  score [label="Scorer\ndiagnosis vs known answer"];
  sentry [label="Sentry\nTraces · AI Agents dashboards\nConversations · Logs\nrelease = version of the agent", fillcolor="#ece8fb", color="#6a4ce2", penwidth=2];
  {rank=same; alert; gpu}
  {rank=same; ollama; world; score}
  alert -> chat;
  chat -> ollama [dir=both]; tool -> world [dir=both];
  gpu -> chat [style=dashed, label="energy per call"];
  tool -> score [label="submit_diagnosis"];
  chat -> sentry [color="#6a4ce2", penwidth=1.6]; tool -> sentry [color="#6a4ce2", penwidth=1.6, label="spans + warnings"];
}
'''


def fig_architecture():
    subprocess.run(["dot", "-Tpng", "-o", f"{OUT}/architecture.png"], input=DOT.encode(), check=True)
    print("wrote", f"{OUT}/architecture.png")


# 6. screenshots: crop the navigation sidebar, add callouts ------------------------------
SIDEBAR = 258
BOXES = {  # callouts in original pixel coordinates
    "03-mistral-call1-495-tokens": [(424, 411, 596, 438)],
    "04-mistral-call2-310-tokens": [(424, 411, 610, 438)],
    "09-baseline-tools-table": [(272, 545, 1488, 585)],
}


def font(size, bold=True):
    for f in font_manager.findSystemFonts():
        if "Inter" in os.path.basename(f):
            ft = ImageFont.truetype(f, size)
            try:
                ft.set_variation_by_name("Bold" if bold else "Regular")
            except Exception:
                pass
            return ft
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def crop_all():
    for p in sorted(glob.glob("screenshots/*.jpg")):
        name = os.path.basename(p)[:-4]
        im = Image.open(p).convert("RGB")
        d = ImageDraw.Draw(im)
        for box in BOXES.get(name, []):
            d.rounded_rectangle(box, radius=6, outline=RED, width=4)
        left = 210 if name[:2] in ("18", "19", "20") else SIDEBAR  # later captures used a smaller page zoom
        im.crop((left, 0, im.width, im.height)).save(f"screenshots/crop/{name}.jpg", quality=92)
    print("wrote screenshots/crop/*.jpg")


def snippet(name, box, scale):
    im = Image.open(f"screenshots/{name}.jpg").convert("RGB").crop(box)
    return im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)


def hero():
    """Side-by-side of the two model calls: the picture that carries the post."""
    box = (326, 262, 1010, 712)
    W, H, pad, head = 684, 450, 28, 86
    canvas = Image.new("RGB", (W * 2 + pad * 3, H + head + pad), "white")
    d = ImageDraw.Draw(canvas)
    for i, (name, title, tb) in enumerate((
            ("03-mistral-call1-495-tokens", "Model call 1: 495 input tokens", (424, 411, 596, 438)),
            ("04-mistral-call2-310-tokens", "Model call 2, one tool result later: 310", (424, 411, 610, 438)))):
        x = pad + i * (W + pad)
        im = Image.open(f"screenshots/{name}.jpg").convert("RGB")
        ImageDraw.Draw(im).rounded_rectangle(tb, radius=6, outline=RED, width=4)
        canvas.paste(im.crop(box), (x, head))
        d.rectangle((x, head, x + W - 1, head + H - 1), outline="#cfcfcf", width=2)
        d.text((x, 30), title, fill=INK, font=font(30))
    canvas.save(f"{OUT}/hero-495-310.png")
    print("wrote", f"{OUT}/hero-495-310.png")


def before_after():
    """Sentry's Tools dashboard for the first and the last release, stacked."""
    names = (("08-baseline-tools-dashboard", "Before  ·  release baseline: 438 tool calls, 64 failed"),
             ("12-fixed-r3-tools-dashboard", "After  ·  release fixed-r3: 777 tool calls, 5 failed"))
    box, head, pad = (0, 160, 1254, 550), 64, 24
    w, h = box[2] - box[0], box[3] - box[1]
    canvas = Image.new("RGB", (w + pad * 2, (h + head) * 2 + pad), "white")
    d = ImageDraw.Draw(canvas)
    for i, (name, title) in enumerate(names):
        im = Image.open(f"screenshots/crop/{name}.jpg").convert("RGB")
        ImageDraw.Draw(im).rounded_rectangle((632, 178, 790, 214), radius=6, outline=RED, width=4)
        y = i * (h + head)
        d.text((pad, y + 16), title, fill=INK, font=font(28))
        canvas.paste(im.crop(box), (pad, y + head))
        d.rectangle((pad, y + head, pad + w - 1, y + head + h - 1), outline="#cfcfcf", width=2)
    canvas.save(f"{OUT}/tools-before-after.png")
    print("wrote", f"{OUT}/tools-before-after.png")


def cover():
    """1000x420 cover at 2x."""
    c = Image.new("RGB", (2000, 840), "#16131f")
    d = ImageDraw.Draw(c)
    d.text((90, 90), "SENTRY AGENT TRACING  ·  NIGHT SHIFT", fill="#a99cf5", font=font(34))
    d.text((90, 170), "495", fill="white", font=font(190))
    d.text((520, 150), "→", fill="#a99cf5", font=ImageFont.truetype("DejaVuSans-Bold.ttf", 170))
    d.text((720, 170), "310", fill="white", font=font(190))
    d.text((90, 420), "The conversation got longer.", fill="white", font=font(56))
    d.text((90, 495), "The prompt got shorter.", fill="white", font=font(56))
    d.text((90, 610), "No error anywhere. Only the input token count showed it.", fill="#c9c4dc", font=font(36, False))
    d.text((90, 700), "4 local models · 6 incidents · 13 of 72 correct before, 42 after", fill="#a99cf5", font=font(34))
    for i, (name, tb) in enumerate((("03-mistral-call1-495-tokens", (424, 411, 596, 438)),
                                    ("04-mistral-call2-310-tokens", (424, 411, 610, 438)))):
        im = Image.open(f"screenshots/{name}.jpg").convert("RGB")
        ImageDraw.Draw(im).rounded_rectangle(tb, radius=6, outline=RED, width=3)
        s = im.crop((330, 268, 760, 466))
        s = s.resize((int(s.width * 1.6), int(s.height * 1.6)), Image.LANCZOS)
        x, y = 1240, 80 + i * 360
        d.rounded_rectangle((x - 8, y - 8, x + s.width + 8, y + s.height + 8), radius=14, fill="white")
        c.paste(s, (x, y))
    c.save(f"{OUT}/cover.png")
    print("wrote", f"{OUT}/cover.png")


if __name__ == "__main__":
    fig_correct()
    fig_tokens_energy()
    fig_token_drop()
    fig_thinking()
    fig_architecture()
    crop_all()
    hero()
    before_after()
    cover()
