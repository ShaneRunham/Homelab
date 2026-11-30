from PIL import Image, ImageDraw, ImageFont
N = "/usr/share/fonts/google-noto/"
hd, sm = ImageFont.truetype(N + "NotoSans-Bold.ttf", 34), ImageFont.truetype(N + "NotoSans-Regular.ttf", 22)
rows = [("A_wheel", "A · WHEEL MARK", "Your circle logo, grown up: the ring is a dirt-bike tyre."),
        ("B_patch", "B · CLUB PATCH", "Motorcycle-club crest with rockers. Made for merch and roles."),
        ("C_racing", "C · RACING WORDMARK", "Bold racing italic with speed lines. Closest to BLS's title style.")]
W, RH = 2000, 640
sheet = Image.new("RGB", (W, RH * 3), (20, 18, 19)); d = ImageDraw.Draw(sheet)
fit = lambda im, w, h: im.resize((int(im.width * min(w / im.width, h / im.height)), int(im.height * min(w / im.width, h / im.height))), Image.LANCZOS)
for i, (f, title, note) in enumerate(rows):
    y = i * RH; lg = Image.open(f + ".png").convert("RGBA"); sq = f != "C_racing"
    d.text((40, y + 26), title, font=hd, fill=(255, 40, 110)); d.text((40, y + 70), note, font=sm, fill=(200, 196, 198))
    big = fit(lg, 760, 480); sheet.paste(big, (40 + (760 - big.width) // 2, y + 120 + (480 - big.height) // 2), big)
    lg2 = Image.open("C_racing_light.png").convert("RGBA") if f == "C_racing" else lg
    lt = Image.new("RGB", (520, 480), (242, 238, 240)); s2 = fit(lg2, 440, 400); lt.paste(s2, ((520 - s2.width) // 2, (480 - s2.height) // 2), s2)
    sheet.paste(lt, (840, y + 120)); d.text((850, y + 606), "on light", font=sm, fill=(160, 156, 158))
    ic = Image.new("RGBA", (1024, 1024), (14, 12, 13, 255)); g = fit(lg, 900 if sq else 940, 900 if sq else 600); ic.alpha_composite(g, ((1024 - g.width) // 2, (1024 - g.height) // 2))
    m = Image.new("L", (1024, 1024), 0); ImageDraw.Draw(m).ellipse((0, 0, 1023, 1023), fill=255); x = 1420
    for sz in (160, 96, 48, 32):
        sheet.paste(ic.resize((sz, sz), Image.LANCZOS).convert("RGB"), (x, y + 120 + (160 - sz) // 2), m.resize((sz, sz), Image.LANCZOS)); x += sz + 30
    d.text((1420, y + 300), "server icon sizes", font=sm, fill=(160, 156, 158))
sheet.save("concepts_sheet.png"); print(sheet.size)
