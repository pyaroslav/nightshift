"""Cut the captioned demo: terminal recording + the same runs' evidence from Sentry.

    python demo/build_video.py     # needs ffmpeg, pillow; run make_figures.py first
"""
import os, subprocess, textwrap, sys
from PIL import Image, ImageDraw
sys.path.insert(0, ".")
from make_figures import font

W, H, BG, FG, ACC, DIM = 1920, 1080, "#16131f", "#ffffff", "#a99cf5", "#c9c4dc"
TMP = "demo/.build"
os.makedirs(TMP, exist_ok=True)
SRC = "demo/nightshift-demo.mp4"


def slide(name, kicker, title, image=None, note=None):
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    d.text((80, 50), kicker.upper(), fill=ACC, font=font(30))
    d.text((80, 100), title, fill=FG, font=font(50))
    top = 200
    if image:
        im = Image.open(image).convert("RGB")
        s = min((W - 160) / im.width, (H - top - (110 if note else 50)) / im.height)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        x = (W - im.width) // 2
        d.rounded_rectangle((x - 10, top - 10, x + im.width + 10, top + im.height + 10), radius=14, fill="white")
        c.paste(im, (x, top))
    if note:
        d.text((80, H - 85), note, fill=DIM, font=font(32, False))
    c.save(f"{TMP}/{name}.png")
    return f"{TMP}/{name}.png"


def panel(name, step, title, lines):
    """Right-hand caption panel shown beside the terminal."""
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    x = 1150
    d.text((x, 90), step.upper(), fill=ACC, font=font(30))
    y = 150
    for l in textwrap.wrap(title, 24):
        d.text((x, y), l, fill=FG, font=font(52)); y += 66
    y += 30
    for line in lines:
        for i, l in enumerate(textwrap.wrap(line, 38)):
            d.text((x, y), ("•  " if i == 0 else "    ") + l, fill=DIM, font=font(31, False)); y += 44
        y += 18
    d.text((x, H - 90), "Night Shift  ·  Sentry Agent Tracing", fill="#6f6a85", font=font(26, False))
    c.save(f"{TMP}/{name}.png")
    return f"{TMP}/{name}.png"


def still(png, secs, out):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", str(secs), "-i", png, "-vf",
                    f"fade=t=in:st=0:d=0.3,fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "18", out], check=True)


def term(png, start, end, out):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png, "-ss", str(start), "-to", str(end), "-i", SRC,
                    "-filter_complex", "[1:v]scale=-2:1040[t];[0:v][t]overlay=30:20:shortest=1,fps=30,format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", out], check=True)


parts = []
def add(fn, *a):
    out = f"{TMP}/part{len(parts):02d}.mp4"; fn(*a, out); parts.append(out)

add(still, slide("s0", "Sentry Agent Tracing Challenge", "Night Shift: an on-call agent on local models", "figures/cover.png",
                 "Every run below sends its model calls, tool calls and token usage to Sentry."), 5)
add(term, panel("p1", "1 of 3 · before", "Baseline agent, mistral-small3.2",
                ["An alert fires and the agent starts investigating.",
                 "Watch the input tokens: in=495 on the first model call, in=310 on the second.",
                 "The run ends with no diagnosis. Nothing errored."]), 0, 11.5)
add(still, slide("s1", "The same failure in Sentry", "Two model calls from one trace of this incident", "figures/hero-495-310.png",
                 "The second call carries a tool call and its result, and is 185 tokens shorter: the tool definitions are gone."), 8)
add(still, slide("s2", "Why", "Ollama's chat template stopped sending the tools", "figures/token-drop.png",
                 "Red: baseline. Blue: the fixed agent on the same incident, where the prompt grows as it should."), 7)
add(term, panel("p2", "2 of 3 · after", "Fixed agent, same model, same incident",
                ["The harness detects the token drop and re-anchors the tools.",
                 "Logs are grouped by pattern, so the model can read them.",
                 "Diagnosis matches the known root cause.",
                 "A follow-up turn joins the same Sentry conversation."]), 14.5, 30)
add(still, slide("s3", "A fixed run in Sentry", "Agent Activity: model calls and tool calls in order", "screenshots/crop/13-qwen3-fixed-trace.jpg",
                 "Same incident on qwen3:8b: four model calls, four tools, 6.35 s, correct."), 7)
add(term, panel("p3", "3 of 3 · cheaper", "gemma4:e4b with thinking off",
                ["A different incident: an expired certificate.",
                 "Correct in about one second.",
                 "Across the benchmark this costs one correct answer in 18 and uses a fifth of the energy."]), 32.7, 43.5)
add(still, slide("s4", "Result", "13 of 72 correct before, 42 of 72 after three rounds", "figures/correct-by-version.png",
                 "4 local models × 6 incidents × 3 runs. Code, data and all Sentry screenshots: github.com/pyaroslav/nightshift"), 9)

open(f"{TMP}/list.txt", "w").write("".join(f"file '{os.path.basename(p)}'\n" for p in parts))
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", f"{TMP}/list.txt", "-c:v", "libx264", "-crf", "20",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "demo/nightshift-walkthrough.mp4"], check=True)
print("wrote demo/nightshift-walkthrough.mp4")
