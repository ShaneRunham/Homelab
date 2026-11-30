import asyncio, os, discord
from dotenv import load_dotenv; load_dotenv(os.path.expanduser("~/homelab/inspect-bot/.env"))
i = discord.Intents.none(); i.guilds = i.members = True; c = discord.Client(intents=i)
PINK = 0xFF286E; RB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rb")
@c.event
async def on_ready():
    try:
        g = c.get_guild(int(os.environ["GUILD_ID"])); me = discord.utils.get(g.members, name="blackichan69")
        f = lambda n: next(ch for ch in g.text_channels if ch.name.endswith(n)).mention
        RR, T, M = f("rideout-rules"), f("・trades"), f("・media")
        text = ("## 📕 Server rules\nFollow these and you'll never hear from staff.\n\n"
                "**1. Respect the crew.** Banter's fine. Bullying, slurs and hate aren't. Beef goes to staff, not the chat.\n"
                "**2. Keep it clean.** No NSFW, gore or shock content, including names and pfps.\n"
                "**3. Don't spam.** No floods, mass pings or pinging everyone.\n"
                f"**4. Right channel, right thing.** Trades in {T}, clips in {M}.\n"
                "**5. No scams.** Always use the in-game trade pop-up. Scammers get banned, no second chances.\n"
                "**6. No advertising.** Other servers and crews need staff OK first, DMs included.\n"
                "**7. Keep private stuff private.** Don't share anyone's personal info, DMs or staff chats.\n"
                "**8. One account each.** No alts, and no dodging a punishment.\n"
                "**9. Follow Discord's and Roblox's rules.** They apply here too.\n"
                "### If you break them\n⚠️ Warning › 🔇 Timeout › 👢 Kick › 🔨 Ban\n"
                "Scams, hate, NSFW and leaks skip straight to a ban.\n\n"
                f"-# Rideouts have their own rules and strikes: {RR} · Staff have the final say · Being here means you agree to these.\n"
                "### ⚔ DPGS — Earn your spot.")
        e = discord.Embed(colour=PINK, description=text); e.set_image(url="attachment://r.png")
        await me.send("# 📕 Server rules: A, refined again\n-# Preview only, nothing posted. Changes: drama folded into rule 1, new rule 7 (no leaking personal info, DMs or staff chats), "
                      "tighter wording on 2, 3, 5, 6, and the punishments got their own heading.",
                      embed=e, file=discord.File(os.path.join(RB, "a.png"), "r.png"))
        print("sent")
    finally:
        await c.close()
asyncio.run(c.start(os.environ["INSPECT_BOT_TOKEN"]))
