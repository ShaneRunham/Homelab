"""Three DPGS logo concepts as true vector SVG (letters converted to outlines)."""
import math
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
F = {"racing": "fonts/RacingSansOne-Regular.ttf", "ops": "fonts/BlackOpsOne-Regular.ttf",
     "russo": "fonts/RussoOne-Regular.ttf", "anton": "fonts/Anton-Regular.ttf"}
_cache = {}
def font(k):
    if k not in _cache: _cache[k] = TTFont(F[k])
    return _cache[k]
PINK, WHITE, INK, CHAR = "#FF286E", "#F7F2F4", "#0E0C0D", "#3E3539"

def text_width(k, s, size, track=0):
    f = font(k); upm = f["head"].unitsPerEm; cmap = f.getBestCmap(); hm = f["hmtx"]
    return sum(hm[cmap[ord(c)]][0] for c in s) * size / upm + track * (len(s) - 1)

def text_path(k, s, size, x, y, track=0, skew=0.0, anchor="middle"):
    """Path data for s with baseline at y. anchor: start|middle|end."""
    f = font(k); upm = f["head"].unitsPerEm; gs = f.getGlyphSet(); cmap = f.getBestCmap(); hm = f["hmtx"]
    sc = size / upm; w = text_width(k, s, size, track)
    x0 = x - (w / 2 if anchor == "middle" else w if anchor == "end" else 0)
    pen = SVGPathPen(gs)
    for c in s:
        g = cmap[ord(c)]
        tp = TransformPen(pen, (sc, 0, -sc * skew, -sc, x0, y)) if False else TransformPen(pen, (sc, 0, sc * skew, -sc, x0, y))
        gs[g].draw(tp); x0 += hm[g][0] * sc + track
    return pen.getCommands()

def arc_text(k, s, size, cx, cy, r, centre_deg, track=0, bottom=False):
    """Glyphs placed along a circle, reading left-to-right (top arc) or along the bottom (bottom arc)."""
    f = font(k); upm = f["head"].unitsPerEm; gs = f.getGlyphSet(); cmap = f.getBestCmap(); hm = f["hmtx"]
    sc = size / upm; total = text_width(k, s, size, track); out = []
    ang = math.radians(centre_deg) - (total / 2 / r) * (-1 if bottom else 1)
    for c in s:
        g = cmap[ord(c)]; adv = hm[g][0] * sc
        a = ang + (adv / 2 / r) * (-1 if bottom else 1)
        px, py = cx + r * math.sin(a), cy - r * math.cos(a)
        rot = a + (math.pi if bottom else 0)
        cs, sn = math.cos(rot), math.sin(rot)
        # glyph local: centre x at 0, baseline at 0 (bottom arc: flip so letters stay upright)
        pen = SVGPathPen(gs)
        ox = -adv / 2
        if bottom:  # upright text on the bottom: baseline outward
            m = (sc * cs, sc * sn, sc * sn, -sc * cs, px + ox * cs, py + ox * sn)
            m = (sc * math.cos(a - math.pi), sc * math.sin(a - math.pi), -sc * -math.sin(a - math.pi), -sc * math.cos(a - math.pi), 0, 0)
        tx = lambda lx, ly: (px + lx * math.cos(rot) - ly * math.sin(rot), py + lx * math.sin(rot) + ly * math.cos(rot))
        # build affine: local (u,v) font units -> world
        a11, a21 = sc * math.cos(rot), sc * math.sin(rot)
        a12, a22 = sc * math.sin(rot), -sc * math.cos(rot)
        e, fy = tx(ox, 0)
        gs[g].draw(TransformPen(pen, (a11, a21, a12, a22, e, fy)))
        out.append(pen.getCommands())
        ang += ((adv + track) / r) * (-1 if bottom else 1)
    return " ".join(out)

def svg(body, w=1000, h=1000, bg=None):
    b = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{b}{body}</svg>'

# ---------- A · Wheel mark ----------
def concept_a():
    cx = cy = 500; parts = []
    knobs = []
    n = 44
    for i in range(n):
        for row, (r0, r1, wdeg, off) in enumerate(((452, 488, 4.4, 0), (430, 462, 3.0, 0.5))):
            a = math.radians((i + off) * 360 / n)
            ca, sa = math.cos(a), math.sin(a)
            hw0 = math.radians(wdeg) * r0 / 2; hw1 = math.radians(wdeg * .78) * r1 / 2
            pts = [(cx + r0 * sa - hw0 * ca, cy - r0 * ca - hw0 * sa), (cx + r1 * sa - hw1 * ca, cy - r1 * ca - hw1 * sa),
                   (cx + r1 * sa + hw1 * ca, cy - r1 * ca + hw1 * sa), (cx + r0 * sa + hw0 * ca, cy - r0 * ca + hw0 * sa)]
            knobs.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z")
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="452" fill="{CHAR}"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="410" fill="none" stroke="#2C2528" stroke-width="6"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="385" fill="none" stroke="#2C2528" stroke-width="4"/>')
    parts.append(f'<path d="{" ".join(knobs)}" fill="{CHAR}" stroke="#6A5D63" stroke-width="2.5" stroke-linejoin="round"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="452" fill="none" stroke="#6A5D63" stroke-width="2.5"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="360" fill="{INK}"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="352" fill="none" stroke="{PINK}" stroke-width="16"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="322" fill="none" stroke="{PINK}" stroke-width="3" opacity=".55"/>')
    parts.append(f'<path d="{text_path("russo", "DPGS", 190, cx, cy + 58, track=-2)}" fill="{WHITE}"/>')
    parts.append(f'<rect x="{cx-170}" y="{cy+90}" width="340" height="10" fill="{PINK}"/>')
    parts.append(f'<path d="{text_path("anton", "BIKELIFE CREW", 40, cx, cy + 160, track=10)}" fill="{WHITE}" opacity=".9"/>')
    parts.append(f'<path d="{text_path("anton", "DONTPANICGANGERS", 36, cx, cy - 130, track=8)}" fill="{PINK}"/>')
    return svg("".join(parts))

# ---------- B · Club patch ----------
def concept_b():
    cx, cy = 500, 505; p = []
    # top rocker: thick arc band
    def band(r_out, r_in, a0, a1):
        A0, A1 = math.radians(a0), math.radians(a1)
        pt = lambda r, a: (cx + r * math.sin(a), cy - r * math.cos(a))
        (x1, y1), (x2, y2), (x3, y3), (x4, y4) = pt(r_out, A0), pt(r_out, A1), pt(r_in, A1), pt(r_in, A0)
        large = 1 if (a1 - a0) % 360 > 180 else 0
        return f"M{x1:.1f},{y1:.1f} A{r_out},{r_out} 0 {large} 1 {x2:.1f},{y2:.1f} L{x3:.1f},{y3:.1f} A{r_in},{r_in} 0 {large} 0 {x4:.1f},{y4:.1f}Z"
    p.append(f'<path d="{band(470, 372, -62, 62)}" fill="{INK}" stroke="{PINK}" stroke-width="10" stroke-linejoin="round"/>')
    p.append(f'<path d="{band(458, 384, -60, 60)}" fill="none" stroke="{PINK}" stroke-width="2.5" stroke-dasharray="9 7" opacity=".7"/>')
    p.append(f'<path d="{arc_text("anton", "DONTPANICGANGERS", 62, cx, cy, 398, 0, track=6)}" fill="{WHITE}"/>')
    p.append(f'<path d="{band(470, 372, 128, 232)}" fill="{INK}" stroke="{PINK}" stroke-width="10" stroke-linejoin="round"/>')
    p.append(f'<path d="{band(458, 384, 130, 230)}" fill="none" stroke="{PINK}" stroke-width="2.5" stroke-dasharray="9 7" opacity=".7"/>')
    p.append(f'<path d="{arc_text("anton", "BIKELIFE  CREW", 62, cx, cy, 443, 180, track=8, bottom=True)}" fill="{WHITE}"/>')
    # centre disc
    p.append(f'<circle cx="{cx}" cy="{cy}" r="335" fill="{PINK}"/>')
    p.append(f'<circle cx="{cx}" cy="{cy}" r="318" fill="{INK}"/>')
    p.append(f'<circle cx="{cx}" cy="{cy}" r="300" fill="none" stroke="{PINK}" stroke-width="4" stroke-dasharray="14 10"/>')
    p.append(f'<path d="{text_path("ops", "DPGS", 200, cx, cy + 70)}" fill="{WHITE}"/>')
    for sx in (-1, 1):  # small stars either side
        x = cx + sx * 220; y = cy - 120; r1, r2 = 22, 9
        pts = " ".join(f"{x + (r1 if i % 2 == 0 else r2) * math.sin(math.radians(i * 36)):.1f},{y - (r1 if i % 2 == 0 else r2) * math.cos(math.radians(i * 36)):.1f}" for i in range(10))
        p.append(f'<polygon points="{pts}" fill="{PINK}"/>')
    p.append(f'<path d="{text_path("anton", "EARN YOUR SPOT", 40, cx, cy + 150, track=8)}" fill="{PINK}"/>')
    return svg("".join(p))

# ---------- C · Racing wordmark ----------
def concept_c(light=False):
    WHITE = INK if light else globals()['WHITE']
    w, h = 1600, 700; p = []; cx, base = 820, 430
    d = text_path("racing", "DPGS", 360, cx, base, track=-6)
    p.append(f'<path d="{text_path("racing", "DPGS", 360, cx + 16, base + 14, track=-6)}" fill="{PINK}"/>')
    p.append(f'<path d="{d}" fill="{WHITE}"/>')
    xs = cx - text_width("racing", "DPGS", 360, -6) / 2 + 30
    for i, (y, ln) in enumerate(((200, 260), (262, 380), (324, 300), (386, 200))):  # speed lines trailing off the D
        x1 = xs - 30 - (y - 200) * .32
        p.append(f'<path d="M{x1 - ln},{y} L{x1},{y} L{x1 - 7},{y + 22} L{x1 - ln - 7},{y + 22}Z" fill="{PINK if i % 2 == 0 else WHITE}"/>')
    # under-bar with name
    bar_y = base + 40
    p.append(f'<path d="M{cx - 470},{bar_y} L{cx + 520},{bar_y} L{cx + 500},{bar_y + 72} L{cx - 490},{bar_y + 72}Z" fill="{PINK}"/>')
    p.append(f'<path d="{text_path("anton", "DONTPANICGANGERS", 54, cx + 15, bar_y + 59, track=14, skew=.2)}" fill="{'#F7F2F4' if light else INK}"/>')
    return svg("".join(p), w, h)

if __name__ == "__main__":
    for name, fn in (("A_wheel", concept_a), ("B_patch", concept_b), ("C_racing", concept_c)):
        open(f"{name}.svg", "w").write(fn()); print(name)
    open("C_racing_light.svg", "w").write(concept_c(light=True))
