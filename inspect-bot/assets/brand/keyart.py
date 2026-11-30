"""DPGS key art v2: esports-style graphic. invite_bg (1920x1080, centre left calm for Discord's invite box) + icon."""
import math, random, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops
random.seed(7)
X = 2  # supersample
W, H = 1920 * X, 1080 * X
FONT = "/usr/share/fonts/google-noto/NotoSans-ExtraCondensedBlack.ttf"
SEMI = "/usr/share/fonts/google-noto/NotoSans-SemiBold.ttf"
BOLD = "/usr/share/fonts/google-noto/NotoSans-Bold.ttf"
PINK, HOT, WHITE = (255, 40, 110), (255, 92, 150), (246, 238, 242)
LOGO = "/home/shanerunham/homelab/inspect-bot/assets/server_icon.png"
f = lambda p, s: ImageFont.truetype(p, int(s * X))
def L(): return Image.new("RGBA", (W, H), (0, 0, 0, 0))
def fade(im, k): a = im.getchannel("A").point(lambda v: int(v * k)); im.putalpha(a); return im
def comp(base, *layers):
    for l in layers: base = Image.alpha_composite(base, l)
    return base
def radial(cx, cy, r, col, k):
    g = L(); d = ImageDraw.Draw(g); d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (255,))
    return fade(g.filter(ImageFilter.GaussianBlur(r * 0.55)), k)
def tracked(d, xy, s, font, fill, track, anchor_right=False):
    x, y = xy; ws = [d.textlength(c, font=font) for c in s]; tot = sum(ws) + track * (len(s) - 1)
    if anchor_right: x -= tot
    for c, w in zip(s, ws): d.text((x, y), c, font=font, fill=fill); x += w + track
    return tot

def background():
    bg = Image.new("RGBA", (W, H))
    top, bot = (20, 5, 14), (5, 3, 8)
    small = Image.new("L", (192, 108))
    small.putdata([int(255 * min(1, max(0, (x / 191 * .7 + y / 107 * .3)))) for y in range(108) for x in range(192)])
    grad = small.resize((W, H), Image.BICUBIC)
    bg = Image.composite(Image.new("RGBA", (W, H), bot + (255,)), Image.new("RGBA", (W, H), top + (255,)), grad)
    return comp(bg, radial(int(W * .205), int(H * .42), int(H * .5), PINK, .34), radial(int(W * .9), int(H * .15), int(H * .5), (120, 40, 255), .16))

def streaks(region_x, ang=-9, n=70, k=1.0):
    s = L(); d = ImageDraw.Draw(s)
    for _ in range(n):
        y = random.gauss(H * .55, H * .2); x0 = random.uniform(*region_x); ln = random.uniform(.08, .35) * W
        a = int(random.uniform(18, 90) * k); w = random.choice([1, 1, 2, 3]) * X
        dx, dy = ln * math.cos(math.radians(ang)), ln * math.sin(math.radians(ang))
        d.line([(x0, y), (x0 + dx, y + dy)], fill=PINK + (a,), width=w)
    return s

def tread(cx, cy, length, width, ang, alpha):
    """Knobby dirt-bike tyre track: two rows of offset chevron blocks along a band."""
    t = Image.new("RGBA", (int(length), int(width)), (0, 0, 0, 0)); d = ImageDraw.Draw(t)
    step = width * .42
    for i in range(int(length / step) + 2):
        x = i * step
        for row in range(3):
            off = (step / 2) if row == 1 else 0
            y0 = width * (.04 + row * .33); hh = width * .25; ww = step * (.62 if row == 1 else .5)
            d.rounded_rectangle((x + off, y0, x + off + ww, y0 + hh), radius=int(hh * .25), fill=PINK + (alpha,))
    fadem = Image.linear_gradient("L").rotate(90, expand=True).resize(t.size)
    t.putalpha(ImageChops.multiply(t.getchannel("A"), fadem))
    t = t.rotate(ang, expand=True, resample=Image.BICUBIC)
    out = L(); out.alpha_composite(t, (int(cx - t.width / 2), int(cy - t.height / 2))); return out

def outline_word(word, size, xy, alpha, anchor="lm", stroke=3):
    o = L(); d = ImageDraw.Draw(o); fo = f(FONT, size)
    d.text(xy, word, font=fo, fill=(0, 0, 0, 0), stroke_width=stroke * X, stroke_fill=PINK + (alpha,), anchor=anchor)
    return o

def logo_layer(cx, cy, size):
    lg = Image.open(LOGO).convert("RGB").resize((size, size), Image.LANCZOS).filter(ImageFilter.UnsharpMask(3, 60, 2))
    lum = lg.convert("L").point(lambda v: min(255, int(v * 1.6)))
    m = Image.new("L", (size, size), 0); ImageDraw.Draw(m).ellipse((4, 4, size - 4, size - 4), fill=255)
    lg = lg.convert("RGBA"); lg.putalpha(ImageChops.multiply(lum, m))
    o = L(); o.alpha_composite(lg, (int(cx - size / 2), int(cy - size / 2)))
    return comp(fade(o.filter(ImageFilter.GaussianBlur(40 * X)), .9), o)

def grain_vignette(im, amount=10):
    n = Image.effect_noise((W // 2, H // 2), 40).resize((W, H)).convert("L")
    g = Image.merge("RGBA", (n, n, n, n.point(lambda v: amount)))
    im = Image.alpha_composite(im, g)
    v = Image.new("L", (W, H), 0); ImageDraw.Draw(v).ellipse((-W * .25, -H * .35, W * 1.25, H * 1.35), fill=255)
    v = v.filter(ImageFilter.GaussianBlur(220 * X))
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 255)); dark.putalpha(ImageChops.invert(v).point(lambda a: int(a * .75)))
    return Image.alpha_composite(im, dark)

def hud(d):
    c, k, t = PINK + (150,), 34 * X, 3 * X
    for (x, y, sx, sy) in ((60 * X, 60 * X, 1, 1), (W - 60 * X, H - 60 * X, -1, -1)):
        d.line([(x, y), (x + sx * k, y)], fill=c, width=t); d.line([(x, y), (x, y + sy * k)], fill=c, width=t)

def invite():
    im = background()
    im = comp(im, streaks((W * .25, W * .9), n=110, k=.7))
    im = comp(im, tread(W * .74, H * .94, W * 1.0, 150 * X, 9, 42))
    cx, cy = int(W * .205), int(H * .40)
    # angled slab behind the lockup: dark glass panel with a thin pink edge
    slab = L(); d0 = ImageDraw.Draw(slab); sk = 90 * X
    poly = [(cx - 380 * X + sk, 110 * X), (cx + 380 * X + sk, 110 * X), (cx + 380 * X - sk, H - 70 * X), (cx - 380 * X - sk, H - 70 * X)]
    d0.polygon(poly, fill=(10, 4, 9, 120)); d0.line(poly + [poly[0]], fill=PINK + (60,), width=2 * X)
    d0.line([poly[1], poly[2]], fill=PINK + (170,), width=4 * X)
    im = comp(im, slab)
    im = comp(im, logo_layer(cx, cy, int(470 * X)))
    d = ImageDraw.Draw(im)
    fw = f(FONT, 60); y = cy + 262 * X
    tw = tracked(ImageDraw.Draw(L()), (0, 0), "DONTPANICGANGERS", fw, WHITE, 5 * X)
    tracked(d, (cx - tw / 2, y), "DONTPANICGANGERS", fw, WHITE + (255,), 5 * X)
    d.line([(cx - 40 * X, y + 96 * X), (cx + 40 * X, y + 96 * X)], fill=PINK + (255,), width=4 * X)
    fs = f(SEMI, 22); s2 = "ROBLOX  ·  BIKELIFE  ·  CREW"
    tw2 = tracked(ImageDraw.Draw(L()), (0, 0), s2, fs, WHITE, 5 * X); tracked(d, (cx - tw2 / 2, y + 114 * X), s2, fs, (210, 190, 200, 255), 5 * X)
    # right column: pillars + tagline
    rx = W - 150 * X; fb = f(FONT, 64)
    for i, word in enumerate(("RIDEOUTS", "BATTLES", "TRADES")):
        y = H * .30 + i * 92 * X
        w = tracked(d, (rx, y), word, fb, (WHITE if i != 1 else HOT) + (235,), 8 * X, anchor_right=True)
        tracked(d, (rx - w - 70 * X, y + 30 * X), f"0{i + 1}", f(BOLD, 22), PINK + (220,), 3 * X)
    d.line([(rx + 40 * X, H * .30 + 12 * X), (rx + 40 * X, H * .30 + 3 * 92 * X - 12 * X)], fill=PINK + (200,), width=4 * X)
    tracked(d, (rx, H * .30 + 3 * 92 * X + 26 * X), "EARN YOUR SPOT.", f(BOLD, 26), PINK + (255,), 7 * X, anchor_right=True)
    hud(d)
    im = grain_vignette(im)
    return im.resize((1920, 1080), Image.LANCZOS).convert("RGB")

def icon(kind):
    global W, H
    W = H = 1024 * X
    im = background()
    im = comp(im, radial(W // 2, H // 2, int(W * .42), PINK, .42), streaks((-W * .2, W * .7), ang=-9, n=60, k=.9))
    d = ImageDraw.Draw(im)
    if kind == "A":
        im = comp(im, logo_layer(W // 2, H // 2, int(W * .80)))
    else:  # B: crisp type monogram
        fo = f(FONT, 340); t = L(); dt = ImageDraw.Draw(t)
        dt.text((W / 2, H * .48), "DPGS", font=fo, fill=WHITE + (255,), anchor="mm")
        t = t.transform(t.size, Image.AFFINE, (1, .18, -H * .09, 0, 1, 0), resample=Image.BICUBIC)  # italic slant
        sh = L(); ImageDraw.Draw(sh).text((W / 2 + 10 * X, H * .48 + 14 * X), "DPGS", font=fo, fill=PINK + (255,), anchor="mm")
        sh = sh.transform(sh.size, Image.AFFINE, (1, .18, -H * .09, 0, 1, 0), resample=Image.BICUBIC)
        im = comp(im, fade(sh.filter(ImageFilter.GaussianBlur(30 * X)), .8), sh, t)
        d = ImageDraw.Draw(im)
        d.rectangle((W * .36, H * .64, W * .64, H * .64 + 12 * X), fill=PINK + (255,))
    d.ellipse((W * .035, H * .035, W * .965, H * .965), outline=PINK + (200,), width=6 * X)
    im = grain_vignette(im, 8)
    return im.resize((1024, 1024), Image.LANCZOS).convert("RGB")

if __name__ == "__main__":
    invite().save("invite_bg.png")
    for k in "AB": icon(k).save(f"icon_{k}.png")
    print("ok")
