"""Short silent teaser GIF for inline use. DEV shows GIFs about 560 px wide, so every card is large type.

    python demo/build_teaser.py     # needs pillow; run make_figures.py first
"""
import sys
from PIL import Image, ImageDraw
sys.path.insert(0, ".")
from make_figures import font

W, H, BG, FG, ACC, DIM = 1120, 630, "#16131f", "#ffffff", "#a99cf5", "#c9c4dc"
SHARP = "screenshots/sharp/"


def card(kicker, lines, image=None, box=None, note=None):
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    d.text((56, 40), kicker.upper(), fill=ACC, font=font(30))
    y = 96
    for line in lines:
        d.text((56, y), line, fill=FG, font=font(58)); y += 76
    if image:
        im = Image.open(image).convert("RGB")
        if box:
            im = im.crop(box)
        room = H - y - (90 if note else 40)
        s = min((W - 112) / im.width, room / im.height)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        x, y0 = (W - im.width) // 2, y + 16
        d.rounded_rectangle((x - 8, y0 - 8, x + im.width + 8, y0 + im.height + 8), radius=12, fill="white")
        c.paste(im, (x, y0))
    if note:
        d.text((56, H - 78), note, fill=DIM, font=font(36, False))
    return c


TOKENS = (40, 468, 1130, 566)   # the Tokens row of a span, in screenshots/sharp/03 and 04
cards = [
    card("Night Shift · Sentry Agent Tracing", ["Model call 1:", "495 input tokens"],
         SHARP + "03-mistral-call1-495-tokens.png", TOKENS),
    card("One tool result later", ["Model call 2:", "310 input tokens"],
         SHARP + "04-mistral-call2-310-tokens.png", TOKENS, "The conversation grew. The prompt shrank."),
    card("What Sentry showed", ["No error. 0 issues.", "No diagnosis.", "Only the token count moved."]),
    card("The cause", ["The chat template stopped", "sending the tool definitions"], "figures/token-drop.png"),
    card("After three rounds of fixes", ["Correct: 13 of 72, then 42", "Failed tool calls: 64, then 5"]),
    card("So it cannot come back silently", ["A Sentry monitor now", "opens an issue"],
         SHARP + "20-monitor-fired.png", (0, 150, 1130, 560)),
    card("Night Shift", ["Full walkthrough with", "terminal runs and sound:", "link below"]),
]
cards[0].save("demo/nightshift-teaser.gif", save_all=True, append_images=cards[1:], duration=[3500] * 6 + [3000],
              loop=0, optimize=True)
print("wrote demo/nightshift-teaser.gif")
