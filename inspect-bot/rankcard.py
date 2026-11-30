"""/rank card (2026-11-30): the Rider Licence look (licence.py) with level, server rank, week XP, badge and an XP bar."""
import io
from licence import *  # W, H, PINK, INK, DIM, GREEN, AMBER, F, layer, glow, tracked, tw, clean, ICON, fonts
from PIL import Image, ImageDraw

def rank_card(avatar, name, level, xp_in, xp_need, rank, members, total, badge, week):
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
    tracked(d, (172, 88), "RIDER RECORD", F(BOLD, 30), (20, 0, 10, 200), 3)
    t = "RIDER LEVEL"; tracked(d, (W - 56 - tw(t, F(BLACK, 96), 5), 14), t, F(BLACK, 96), (20, 0, 10), 5)
    av = Image.open(io.BytesIO(avatar)).convert("RGBA").resize((420, 420), Image.LANCZOS)
    pm = Image.new("L", (420, 420), 0); ImageDraw.Draw(pm).rounded_rectangle((0, 0, 419, 419), radius=30, fill=255); av.putalpha(pm)
    frame = layer(); ImageDraw.Draw(frame).rounded_rectangle((52, 186, 480, 614), radius=34, outline=accent + (255,), width=6)
    card = Image.alpha_composite(card, glow(frame, (18, 6), (0.7, 0.9))); card.alpha_composite(av, (56, 190))
    card = Image.alpha_composite(card, frame); d = ImageDraw.Draw(card)
    x = 530
    nf = 96
    while nf > 56 and tw(name, F(BLACK, nf), 3) > W - 80 - x: nf -= 2
    tracked(d, (x, 180), "NAME", F(BOLD, 30), DIM, 4); tracked(d, (x, 206 + (96 - nf) // 2), name, F(BLACK, nf), INK, 3)
    tracked(d, (x, 340), "LEVEL", F(BOLD, 30), DIM, 4); tracked(d, (x, 360), str(level), F(BLACK, 150), accent, 2)
    tracked(d, (x + 300, 340), "SERVER RANK", F(BOLD, 30), DIM, 4); tracked(d, (x + 300, 376), f"#{rank}", F(MONO, 76), INK, 2)
    tracked(d, (x + 300, 466), f"OF {members} RIDERS", F(BOLD, 28), DIM, 3)
    tracked(d, (x + 590, 340), "THIS WEEK", F(BOLD, 30), DIM, 4); tracked(d, (x + 590, 376), f"{week:,}", F(MONO, 76), INK, 2)
    tracked(d, (x + 590, 466), "XP", F(BOLD, 28), DIM, 3)
    if badge:  # badge pill
        bf = F(BLACK, 50); bw = tw(badge, bf, 4); pill = layer()
        ImageDraw.Draw(pill).rounded_rectangle((x, 540, x + bw + 60, 610), radius=35, outline=GREEN + (255,), width=5)
        card = Image.alpha_composite(card, pill); d = ImageDraw.Draw(card); tracked(d, (x + 30, 545), badge, bf, GREEN, 4)
    # XP bar along the bottom
    bx0, bx1, by = 56, W - 56, 680
    tracked(d, (bx0, by - 46), f"{xp_in:,} / {xp_need:,} XP TO LEVEL {level + 1}", F(BOLD, 32), DIM, 3)
    tracked(d, (bx1 - tw(f"{total:,} XP TOTAL", F(BOLD, 32), 3), by - 46), f"{total:,} XP TOTAL", F(BOLD, 32), DIM, 3)
    d.rounded_rectangle((bx0, by, bx1, by + 54), radius=27, fill=(60, 30, 50, 255))
    fill = layer(); ImageDraw.Draw(fill).rounded_rectangle((bx0, by, bx0 + int((bx1 - bx0) * xp_in / xp_need), by + 54), radius=27, fill=accent + (255,))
    card = Image.alpha_composite(card, glow(fill, (16, 6), (0.6, 1.0))); d = ImageDraw.Draw(card)
    tracked(d, (bx0, 770), "EARN YOUR SPOT", F(BLACK, 48), accent, 8)
    tracked(d, (bx0 + 470, 778), "Chat · voice · clips all count", F(MED, 36), DIM, 1)
    out = io.BytesIO(); card.save(out, "PNG"); return out.getvalue()
