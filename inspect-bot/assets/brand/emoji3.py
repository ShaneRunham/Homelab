"""DPGS emoji v2: one tile family, gloss, matched borders, crisp at small sizes."""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops
OUT = "emoji3"; S = 128; K = 8; B = S * K
FONT = "/usr/share/fonts/google-noto/NotoSans-ExtraCondensedBlack.ttf"
PINK, LPINK, INK = (255, 40, 110), (255, 150, 190), (16, 7, 12)
GREEN, LGREEN, DGREEN = (40, 205, 115), (150, 240, 190), (8, 30, 18)
RED, LRED, DRED = (240, 55, 70), (255, 160, 165), (34, 8, 12)
PAD, R, BW = 6 * K, 30 * K, 7 * K

def tile(fill_top, fill_bot, border):
    im = Image.new("RGBA", (B, B), (0, 0, 0, 0))
    m = Image.new("L", (B, B), 0); ImageDraw.Draw(m).rounded_rectangle((PAD, PAD, B - PAD, B - PAD), R, fill=255)
    g = Image.linear_gradient("L").resize((B, B))
    body = Image.composite(Image.new("RGBA", (B, B), fill_bot + (255,)), Image.new("RGBA", (B, B), fill_top + (255,)), g)
    im.paste(body, (0, 0), m)
    gl = Image.new("L", (B, B), 0); ImageDraw.Draw(gl).rounded_rectangle((PAD + BW, PAD + BW, B - PAD - BW, B * .52), R - BW, fill=34); gl = gl.filter(ImageFilter.GaussianBlur(6 * K))
    im = Image.alpha_composite(im, Image.merge("RGBA", (Image.new("L", (B, B), 255),) * 3 + (ImageChops.multiply(gl, m),)))
    ring = Image.new("L", (B, B), 0); ImageDraw.Draw(ring).rounded_rectangle((PAD, PAD, B - PAD, B - PAD), R, outline=255, width=BW)
    lite = tuple(min(255, int(c + (255 - c) * .55)) for c in border); deep = tuple(int(c * .62) for c in border)
    grad = Image.composite(Image.new("RGBA", (B, B), deep + (255,)), Image.new("RGBA", (B, B), lite + (255,)), Image.linear_gradient("L").resize((B, B)))
    edge = Image.new("RGBA", (B, B), (0, 0, 0, 0)); edge.paste(grad, (0, 0), ring)
    return Image.alpha_composite(im, edge)

def text(im, s, colour, size, glow=False, dy=0):
    L = Image.new("RGBA", im.size, (0, 0, 0, 0)); f = ImageFont.truetype(FONT, size * K)
    ImageDraw.Draw(L).text((B / 2, B / 2 + dy * K), s, font=f, fill=colour + (255,), anchor="mm")
    if glow: im = Image.alpha_composite(im, Image.merge("RGBA", L.split()[:3] + (L.getchannel("A").point(lambda v: v * 6 // 10),)).filter(ImageFilter.GaussianBlur(4 * K)))
    return Image.alpha_composite(im, L)

def shape(im, fn, colour):
    L = Image.new("RGBA", im.size, (0, 0, 0, 0)); fn(ImageDraw.Draw(L), colour + (255,)); return Image.alpha_composite(im, L)

def save(im, name): im.resize((S, S), Image.LANCZOS).save(f"{OUT}/{name}.png"); return name
dark = lambda: tile((34, 12, 24), INK, PINK)
pinkt = lambda: tile((255, 80, 140), (220, 20, 90), LPINK)
made = []
for n in range(1, 10): made.append(save(text(dark(), str(n), PINK, 84, glow=True, dy=-1), f"dpgs_{n}"))
for c in "ABCD": made.append(save(text(pinkt(), c, INK, 84, dy=-1), f"dpgs_{c.lower()}"))
k = K
made.append(save(shape(tile((20, 60, 38), DGREEN, GREEN), lambda d, c: d.line([(36*k, 66*k), (56*k, 86*k), (93*k, 44*k)], fill=c, width=13*k, joint="curve"), LGREEN), "dpgs_yes"))
made.append(save(shape(tile((70, 18, 24), DRED, RED), lambda d, c: (d.line([(42*k, 42*k), (86*k, 86*k)], fill=c, width=13*k), d.line([(86*k, 42*k), (42*k, 86*k)], fill=c, width=13*k)), LRED), "dpgs_no"))
up = [(64, 30), (95, 66), (76, 66), (76, 98), (52, 98), (52, 66), (33, 66)]
made.append(save(shape(tile((20, 60, 38), DGREEN, GREEN), lambda d, c: d.polygon([(x*k, y*k) for x, y in up], fill=c), LGREEN), "dpgs_up"))
made.append(save(shape(tile((70, 18, 24), DRED, RED), lambda d, c: d.polygon([(x*k, (128 - y)*k) for x, y in up], fill=c), LRED), "dpgs_down"))
made.append(save(text(tile((70, 225, 140), (20, 160, 85), LGREEN), "W", DGREEN, 84, dy=-1), "dpgs_w"))
made.append(save(text(tile((255, 95, 105), (200, 30, 45), LRED), "L", DRED, 84, dy=-1), "dpgs_l"))
made.append(save(text(dark(), "OG", PINK, 70, glow=True, dy=-2), "dpgs_og"))
made.append(save(text(dark(), "GG", PINK, 70, glow=True, dy=-2), "dpgs_gg"))
made.append(save(text(pinkt(), "NEW", INK, 54, dy=-1), "dpgs_new"))
live = tile((255, 95, 105), (200, 30, 45), LRED)
made.append(save(text(live, "LIVE", (255, 255, 255), 52, dy=-1), "dpgs_live"))
logo = Image.open("ann/logo3d_crop.png").convert("RGBA"); logo.thumbnail((S, S), Image.LANCZOS)
c = Image.new("RGBA", (S, S), (0, 0, 0, 0)); c.alpha_composite(logo, ((S - logo.width) // 2, (S - logo.height) // 2))
c.save(f"{OUT}/dpgs.png"); made.append("dpgs")
open(f"{OUT}/list.txt", "w").write("\n".join(made)); print(len(made))
