"""Frames (transparent 3D logo) -> animated server icon GIF on a dark background with a soft pink glow, + size checks."""
import glob, os
from PIL import Image, ImageDraw, ImageFilter
K = os.path.expanduser("~/.cache/dpgs-logo"); fr = sorted(glob.glob(f"{K}/anim/f*.png")); S = 512
bg = Image.new("RGBA", (S, S), (12, 9, 11, 255)); g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(g).ellipse((96, 96, 416, 416), fill=(255, 40, 110, 70)); bg = Image.alpha_composite(bg, g.filter(ImageFilter.GaussianBlur(70)))
frames = [Image.alpha_composite(bg, Image.open(f).convert("RGBA")).convert("RGB") for f in fr]
pal = frames[len(frames) // 4].quantize(colors=255, method=Image.Quantize.MEDIANCUT)
q = [f.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG) for f in frames]
q[0].save(f"{K}/dpgs_icon_animated.gif", save_all=True, append_images=q[1:], duration=60, loop=0, optimize=False, disposal=1)
frames[0].save(f"{K}/dpgs_icon_still.png")
# preview: circle crops at Discord sizes (first frame)
m = Image.new("L", (S, S), 0); ImageDraw.Draw(m).ellipse((0, 0, S - 1, S - 1), fill=255)
out = Image.new("RGB", (760, 300), (30, 31, 34)); x = 20
for sz in (256, 128, 64, 48, 32):
    out.paste(frames[0].resize((sz, sz), Image.LANCZOS), (x, 20 + (256 - sz) // 2), m.resize((sz, sz), Image.LANCZOS)); x += sz + 20
out.save(f"{K}/icon_sizes.png")
print(len(frames), "frames", round(os.path.getsize(f"{K}/dpgs_icon_animated.gif") / 1e6, 2), "MB")
