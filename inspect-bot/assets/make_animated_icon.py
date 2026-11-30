# Run from a folder with icons/icon_src.png (the 256px server icon); writes icons/C2_chrome.gif and icons/C3_chrome_glint.gif (the live one, 2026-11-29).
"""Refined chrome shine: soft wide highlight with a bright core, eased motion, steady rest glow, shared palette."""
import math, os
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageDraw
SRC = Image.open("icons/icon_src.png").convert("RGB"); S = SRC.size[0]
PINK = (255, 40, 110)
lum = SRC.convert("L"); logo = lum.point(lambda v: 255 if v > 70 else int(v * 255 / 70))
bloom = Image.composite(Image.new("RGB", SRC.size, PINK), Image.new("RGB", SRC.size, 0), logo).filter(ImageFilter.GaussianBlur(10))
REST = ImageChops.add(SRC, bloom.point(lambda v: int(v * 0.45)))
ease = lambda t: t * t * (3 - 2 * t)

def band(x, width, blur, level):
    b = Image.new("L", SRC.size, 0)
    ImageDraw.Draw(b).polygon([(x - width, 0), (x + width, 0), (x + width - S * 0.7, S), (x - width - S * 0.7, S)], fill=level)
    return b.filter(ImageFilter.GaussianBlur(blur))

def shine(t):
    x = -S * 0.3 + ease(t) * S * 1.9
    soft, core = band(x, 34, 18, 120), band(x, 7, 3, 255)
    light = ImageChops.multiply(ImageChops.lighter(soft, core), logo)
    tint = Image.merge("RGB", (light, light.point(lambda v: int(v * 0.92)), light.point(lambda v: int(v * 0.96))))
    lift = 1 + 0.08 * math.sin(math.pi * t)                 # whole logo lifts a touch as the light passes
    return ImageChops.add(ImageChops.add(ImageEnhance.Brightness(SRC).enhance(lift), bloom.point(lambda v: int(v * (0.45 + 0.15 * math.sin(math.pi * t))))), tint)

def glint(k):                                               # small star sparkle on the top-right of the S; k = size 0..1
    f = REST.copy(); L = Image.new("L", SRC.size, 0); d = ImageDraw.Draw(L)
    cx, cy, r = S * 0.79, S * 0.36, 16 * k
    d.line([(cx - r, cy), (cx + r, cy)], fill=255, width=2); d.line([(cx, cy - r), (cx, cy + r)], fill=255, width=2)
    d.ellipse((cx - r / 4, cy - r / 4, cx + r / 4, cy + r / 4), fill=255)
    L = L.filter(ImageFilter.GaussianBlur(1))
    return ImageChops.add(f, Image.merge("RGB", (L, L, L)))

def build(name, sparkle):
    F, D = [REST], [1800]
    for i in range(36): F.append(shine(i / 35)); D.append(55)
    if sparkle:
        F.append(REST); D.append(120)
        for i in range(1, 11): F.append(glint(ease(i / 10))); D.append(70)   # grows slowly
        F.append(glint(1)); D.append(900)                                     # holds at full size
        for i in range(9, -1, -1): F.append(glint(ease(i / 10))); D.append(70)  # fades slowly
    F.append(REST); D.append(1200)
    sheet = Image.new("RGB", (S, S * len(F)))
    for i, f in enumerate(F): sheet.paste(f, (0, i * S))
    pal = sheet.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    P = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in F]
    P[0].save(f"icons/{name}.gif", save_all=True, append_images=P[1:], duration=D, loop=0, disposal=1)
    print(name, len(F), "frames,", round(sum(D) / 1000, 1), "s,", os.path.getsize(f"icons/{name}.gif") // 1024, "KB")
    return F
fr = build("C2_chrome", False); build("C3_chrome_glint", True)
strip = Image.new("RGB", (S * 4 + 30, S), (30, 31, 34))
for j, k in enumerate((5, 9, 13, 17)): strip.paste(fr[k], (j * (S + 10), 0))
strip.save("icons/c2_strip.png")
