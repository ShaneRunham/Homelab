"""Trace the upscaled DPGS logo into vector paths: SVG for checking + JSON of bezier splines for Blender."""
import json, numpy as np, potrace
from PIL import Image, ImageFilter
SRC, S = "logo_x4_anime.png", 2048
im = Image.open(SRC).convert("RGB").resize((S, S), Image.LANCZOS)
r, g, b = [np.asarray(c, dtype=np.float32) for c in im.split()]
lum = .2126 * r + .7152 * g + .0722 * b
mask = np.maximum(r, lum) > 70           # pink/white ink vs black background
mask = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5))) > 127
yy, xx = np.mgrid[:S, :S]; mask &= ((xx - S / 2) ** 2 + (yy - S / 2) ** 2) < (S * .5) ** 2   # nothing outside the disc
bmp = potrace.Bitmap(~mask)
path = bmp.trace(turdsize=40, turnpolicy=potrace.POTRACE_TURNPOLICY_MINORITY, alphamax=1.0, opticurve=True, opttolerance=0.2)
d, splines = [], []
for curve in path:
    sp = [(curve.start_point.x, curve.start_point.y)]; segs = []
    cmd = f"M{curve.start_point.x:.2f},{curve.start_point.y:.2f}"
    for s in curve.segments:
        if s.is_corner:
            cmd += f" L{s.c.x:.2f},{s.c.y:.2f} L{s.end_point.x:.2f},{s.end_point.y:.2f}"
            segs.append(["L", [s.c.x, s.c.y]]); segs.append(["L", [s.end_point.x, s.end_point.y]])
        else:
            cmd += f" C{s.c1.x:.2f},{s.c1.y:.2f} {s.c2.x:.2f},{s.c2.y:.2f} {s.end_point.x:.2f},{s.end_point.y:.2f}"
            segs.append(["C", [s.c1.x, s.c1.y], [s.c2.x, s.c2.y], [s.end_point.x, s.end_point.y]])
    d.append(cmd + "Z"); splines.append({"start": [curve.start_point.x, curve.start_point.y], "segs": segs})
open("logo_trace.svg", "w").write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">'
    f'<path d="{" ".join(d)}" fill="#FF286E" fill-rule="evenodd"/></svg>')
json.dump({"size": S, "splines": splines}, open("logo_trace.json", "w"))
print("paths", len(splines), "segments", sum(len(s["segs"]) for s in splines))
