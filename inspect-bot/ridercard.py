"""/rider card (2026-12-01): the Rider Licence look (licence.py) with the member's DPGS stats and garage."""
import io
from licence import *
from PIL import Image, ImageDraw
def rider_card(avatar, name, stats, bikes, since):
    name = clean(name).upper(); accent = PINK
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0)); grad = Image.new("RGBA", (W, H)); gd = ImageDraw.Draw(grad)
    for y in range(H):
        t = y / H; gd.line((0, y, W, y), fill=(int(28 + 20 * (1 - t)), int(10 + 4 * t), int(26 + 14 * (1 - t)), 255))
    icon = Image.open(ICON).convert("RGBA").resize((620, 620), Image.LANCZOS)
    icon.putalpha(icon.getchannel("A").point(lambda v: int(v * 0.08))); grad.alpha_composite(icon, (W - 560, 200))
    mask = Image.new("L", (W, H), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=48, fill=255)
    card.paste(grad, (0, 0), mask)
    band = layer(); bd = ImageDraw.Draw(band)
    bd.rounded_rectangle((0, 0, W - 1, 150), radius=48, fill=accent + (255,)); bd.rectangle((0, 100, W - 1, 150), fill=accent + (255,))
    card = Image.alpha_composite(card, band); d = ImageDraw.Draw(card)
    si = Image.open(ICON).convert("RGBA").resize((104, 104), Image.LANCZOS); m = Image.new("L", (104, 104), 0)
    ImageDraw.Draw(m).ellipse((0, 0, 103, 103), fill=255); si.putalpha(m); card.alpha_composite(si, (44, 23))
    tracked(d, (170, 30), "DONTPANICGANGERS!", F(BLACK, 46), (20, 0, 10), 4)
    tracked(d, (172, 88), "CREW FILE", F(BOLD, 30), (20, 0, 10, 200), 3)
    t = "RIDER PROFILE"; tracked(d, (W - 56 - tw(t, F(BLACK, 90), 5), 18), t, F(BLACK, 90), (20, 0, 10), 5)
    av = Image.open(io.BytesIO(avatar)).convert("RGBA").resize((420, 420), Image.LANCZOS)
    pm = Image.new("L", (420, 420), 0); ImageDraw.Draw(pm).rounded_rectangle((0, 0, 419, 419), radius=30, fill=255); av.putalpha(pm)
    frame = layer(); ImageDraw.Draw(frame).rounded_rectangle((52, 186, 480, 614), radius=34, outline=accent + (255,), width=6)
    card = Image.alpha_composite(card, glow(frame, (18, 6), (0.7, 0.9))); card.alpha_composite(av, (56, 190))
    card = Image.alpha_composite(card, frame); d = ImageDraw.Draw(card)
    x = 530; nf = 90
    while nf > 56 and tw(name, F(BLACK, nf), 3) > W - 80 - x: nf -= 2
    tracked(d, (x, 176), "NAME", F(BOLD, 28), DIM, 4); tracked(d, (x, 200), name, F(BLACK, nf), INK, 3)
    for k, (lab, val, col) in enumerate(stats):
        cx, cy = x + (k % 3) * 285, 318 + (k // 3) * 132
        tracked(d, (cx, cy), lab, F(BOLD, 26), DIM, 3); tracked(d, (cx, cy + 28), val, F(BLACK, 60), col, 2)
    tracked(d, (56, 650), "GARAGE", F(BOLD, 28), DIM, 4)
    tracked(d, (56, 684), "  ·  ".join(bikes), F(BLACK, 46), INK, 2)
    tracked(d, (56, 770), "EARN YOUR SPOT", F(BLACK, 48), accent, 8)
    tracked(d, (W - 56 - tw(f"DPGS SINCE {since}", F(BOLD, 34), 3), 780), f"DPGS SINCE {since}", F(BOLD, 34), DIM, 3)
    out = io.BytesIO(); card.save(out, "PNG"); return out.getvalue()
