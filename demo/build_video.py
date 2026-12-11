"""Cut the captioned demo (mp4 and gif): terminal recording + the same runs' evidence from Sentry.

    python demo/build_video.py     # needs ffmpeg, pillow; run make_figures.py first
"""
import os, subprocess, textwrap, sys
from PIL import Image, ImageDraw
sys.path.insert(0, ".")
from make_figures import font

W, H, BG, FG, ACC, DIM = 1920, 1080, "#16131f", "#ffffff", "#a99cf5", "#c9c4dc"
TMP = "demo/.build"
os.makedirs(TMP, exist_ok=True)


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


def split_cast():
    """One clip per demo command, each on a cleared screen just tall enough for its output."""
    import json
    lines = open("demo/nightshift-demo.cast").read().splitlines()
    head, ev = json.loads(lines[0]), [json.loads(l) for l in lines[1:]]
    out = []
    for i, (t0, t1, rows) in enumerate(((0, 8.9, 13), (8.9, 19.8, 33), (19.8, 1e9, 27))):
        seg = [[round(t - t0, 4), k, d] for t, k, d in ev if t0 <= t < t1]
        seg.append([seg[-1][0] + 2.5, "o", ""])
        cast, gif, mp4 = f"{TMP}/seg{i}.cast", f"{TMP}/seg{i}.gif", f"{TMP}/seg{i}.mp4"
        open(cast, "w").write("\n".join([json.dumps({**head, "height": rows})] + [json.dumps(e) for e in seg]) + "\n")
        subprocess.run(["agg", "--font-size", "26", "--speed", "0.55", "--idle-time-limit", "3", "--fps-cap", "15",
                        cast, gif], check=True, capture_output=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", gif, "-vf", "fps=30,pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p",
                        "-c:v", "libx264", "-crf", "16", mp4], check=True)
        out.append(mp4)
    return out


def size(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
    return int(o[0]), int(o[1])


def term(clip, step, title, lines, out, wide=False):
    """Terminal clip with captions: under it when the clip is short and wide, beside it otherwise."""
    w, h = size(clip)
    bw, bh = (W - 60, 520) if wide else (1290, H - 60)
    k = min(bw / w, bh / h)
    tw, th = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    if wide:
        tx, ty = (W - tw) // 2, 210
        d.text((60, 50), step.upper(), fill=ACC, font=font(30))
        d.text((60, 100), title, fill=FG, font=font(52))
        y = ty + th + 50
        for line in lines:
            d.text((60, y), "•  " + line, fill=DIM, font=font(36, False)); y += 62
    else:
        tx, ty = 30, (H - th) // 2
        x, y = tx + tw + 40, 90
        d.text((x, y), step.upper(), fill=ACC, font=font(28)); y += 56
        for l in textwrap.wrap(title, 19):
            d.text((x, y), l, fill=FG, font=font(46)); y += 60
        y += 30
        for line in lines:
            for i, l in enumerate(textwrap.wrap(line, 29)):
                d.text((x, y), ("•  " if i == 0 else "    ") + l, fill=DIM, font=font(29, False)); y += 42
            y += 18
    png = out.replace(".mp4", ".png")
    c.save(png)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png, "-i", clip, "-filter_complex",
                    f"[1:v]scale={tw}:{th}:flags=lanczos[t];[0:v][t]overlay={tx}:{ty}:shortest=1,fps=30,format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", out], check=True)


def still(png, secs, out):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", str(secs), "-i", png, "-vf",
                    f"fade=t=in:st=0:d=0.3,fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "18", out], check=True)


A, B, C = split_cast()
parts = []
def add(fn, *a, **kw):
    out = f"{TMP}/part{len(parts):02d}.mp4"; fn(*a, out, **kw); parts.append(out)

add(still, slide("s0", "Sentry Agent Tracing Challenge", "Night Shift: an on-call agent on local models", "figures/cover.png",
                 "Every run below sends its model calls, tool calls and token usage to Sentry."), 5)
add(term, A, "1 of 3 · before", "Baseline agent on mistral-small3.2",
    ["Watch the input tokens: in=495 on the first model call, in=310 on the second.",
     "The run ends with no diagnosis, and no model call reported an error."], wide=True)
add(still, slide("s1", "The same failure in Sentry", "Two model calls from one baseline Mistral trace", "figures/hero-495-310.png",
                 "From a benchmark run. The second call carries a tool result and is 185 tokens shorter: the tool definitions are gone."), 8)
add(still, slide("s2", "Why", "Ollama's chat template stopped sending the tools", "figures/token-drop.png",
                 "Red: baseline. Blue: the fixed agent on the demo's incident, where the prompt grows as it should."), 7)
add(term, B, "2 of 3 · after", "Fixed agent, same model, same incident",
    ["After each tool result the harness re-sends a one-line user message, so the template renders the tools again.",
     "Logs are grouped by pattern, so the model can read them.",
     "The diagnosis matches the known root cause.",
     "A follow-up turn joins the same Sentry conversation."])
add(still, slide("s3", "A fixed run in Sentry", "Agent Activity: model calls and tool calls in order", "screenshots/crop/13-qwen3-fixed-trace.jpg",
                 "The demo's incident in the benchmark, on qwen3:8b: four model calls, four tools, 6.35 s, correct."), 7)
add(term, C, "3 of 3 · cheaper", "gemma4:e4b with thinking off",
    ["A different incident: an expired certificate.",
     "Correct in about one second.",
     "Across the benchmark, thinking off costs gemma4 one correct answer in 18 and uses a fifth of the energy."])
add(still, slide("s5", "The fixes, as Sentry counts them", "Failed tool calls by release: 64, 42, 24, 16, 5",
                 "screenshots/crop/18-failed-tool-calls-by-release.jpg",
                 "Sentry Explore, tool spans that did not end ok, grouped by release. Each round of fixes is one release."), 8)
add(still, slide("s6", "So it cannot come back silently", "A Sentry monitor opened an issue when the tools went missing",
                 "screenshots/crop/20-monitor-fired.jpg",
                 "Every model call span carries nightshift.tools_dropped. The monitor counts the spans where it is true."), 8)
add(still, slide("s4", "Result", "13 of 72 correct before, 42 of 72 after three rounds", "figures/correct-by-version.png",
                 "4 local models × 6 incidents × 3 runs. Code, data and all Sentry screenshots: github.com/pyaroslav/nightshift"), 9)

open(f"{TMP}/list.txt", "w").write("".join(f"file '{os.path.basename(p)}'\n" for p in parts))
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", f"{TMP}/list.txt", "-c:v", "libx264", "-crf", "20",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "demo/nightshift-walkthrough.mp4"], check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "demo/nightshift-walkthrough.mp4", "-vf",
                "fps=5,scale=1000:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
                "demo/nightshift-walkthrough.gif"], check=True)
print("wrote demo/nightshift-walkthrough.mp4 and .gif")
