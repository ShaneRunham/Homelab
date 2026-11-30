"""Preview sheet for an emoji folder: big grid with names, then real-size usage on Discord dark and light."""
import sys
from PIL import Image, ImageDraw, ImageFont
D, OUTF, TITLE = sys.argv[1], sys.argv[2], sys.argv[3]
made = open(f"{D}/list.txt").read().split()
N = "/usr/share/fonts/google-noto/"
sm, bd, tiny = ImageFont.truetype(N + "NotoSans-Regular.ttf", 22), ImageFont.truetype(N + "NotoSans-Bold.ttf", 22), ImageFont.truetype(N + "NotoSans-Regular.ttf", 15)
hd = ImageFont.truetype(N + "NotoSans-ExtraCondensedBlack.ttf", 46)
cols, cell = 9, 112; W = 60 + cols * cell; rows = (len(made) + cols - 1) // cols
gridh = 120 + rows * (cell + 34); exh = 330
sheet = Image.new("RGBA", (W, gridh + 2 * exh), (49, 51, 56, 255)); d = ImageDraw.Draw(sheet)
d.text((30, 30), TITLE, font=hd, fill=(255, 40, 110))
d.text((32 + d.textlength(TITLE + "  ", font=hd), 50), f"{len(made)} emoji, shown big with their :names:", font=sm, fill=(200, 200, 210))
for i, nm in enumerate(made):
    x = 30 + (i % cols) * cell; y = 120 + (i // cols) * (cell + 34)
    sheet.alpha_composite(Image.open(f"{D}/{nm}.png").resize((80, 80), Image.LANCZOS), (x + 10, y))
    t = f":{nm}:"; d.text((x + 50 - d.textlength(t, font=tiny) / 2, y + 86), t, font=tiny, fill=(181, 186, 193))
EX = [[":dpgs_1:", " **Respect the crew.**", " Banter's fine. Bullying, slurs and hate aren't."],
      [":dpgs_2:", " **Keep it clean.**", " No NSFW, gore or shock content."],
      ["Rideout Friday?  ", ":dpgs_a:", " 9pm UK   ", ":dpgs_b:", " 11pm UK   ", ":dpgs_c:", " Saturday"],
      ["Jason for og chucky?  ", ":dpgs_w:", " 12  ", ":dpgs_l:", " 3      ", ":dpgs_up:", " Ghostface  ", ":dpgs_down:", " RM85"],
      [":dpgs_live:", " **Rideout live in Rideout VC**  ", ":dpgs_new:", " Trades v2  ", ":dpgs_og:", " founder"],
      [":dpgs_yes:", " accepted  ", ":dpgs_no:", " denied      ", ":dpgs:", " ", ":dpgs_gg:", " DPGS — Earn your spot."]]
for j, (bg, fg, label) in enumerate((((49, 51, 56), (219, 222, 225), "Dark theme"), ((255, 255, 255), (49, 51, 56), "Light theme"))):
    y0 = gridh + j * exh; d.rectangle((0, y0, W, y0 + exh), fill=bg + (255,))
    d.text((30, y0 + 14), f"{label}, real size in messages:", font=bd, fill=fg)
    for r, parts in enumerate(EX):
        x, y = 30, y0 + 56 + r * 44
        for p in parts:
            if p.startswith(":"):
                sheet.alpha_composite(Image.open(f"{D}/{p.strip(':')}.png").resize((26, 26), Image.LANCZOS), (int(x), y + 3)); x += 30
            else:
                f = bd if p.strip().startswith("**") else sm; p = p.replace("**", ""); d.text((x, y), p, font=f, fill=fg); x += d.textlength(p, font=f)
sheet.convert("RGB").save(OUTF); print("sheet", sheet.size)
