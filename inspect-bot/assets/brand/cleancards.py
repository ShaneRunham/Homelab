"""Clean, no-banner card style previews to Shane's DMs. DMs only, nothing in the server."""
import asyncio, os, datetime as dt, discord
from zoneinfo import ZoneInfo
from dotenv import load_dotenv; load_dotenv(os.path.expanduser("~/homelab/inspect-bot/.env"))
HERE = os.path.dirname(os.path.abspath(__file__)); K = os.path.expanduser("~/.cache/dpgs-logo")
C = lambda i: f"<#{i}>"
TR, RU, TC, RVC, MED = C(000000000000000000), C(000000000000000000), C(000000000000000000), C(000000000000000000), C(000000000000000000)
PINK, PURPLE, AMBER, RED = 0xFF286E, 0x9664FF, 0xFFAF28, 0xFF3C46
fri = int(dt.datetime(2026, 12, 4, 21, 0, tzinfo=ZoneInfo("Europe/London")).timestamp())
def card(colour, label, title, text, fields=(), footer="DPGS Staff · Earn your spot"):
    e = discord.Embed(colour=colour, title=title, description=text, timestamp=discord.utils.utcnow())
    e.set_author(name=label); e.set_thumbnail(url="attachment://logo.png")
    for n, v, inl in fields: e.add_field(name=n, value=v, inline=inl)
    e.set_footer(text=footer, icon_url="attachment://logo.png"); return e
logo = lambda: discord.File(os.path.join(HERE, "logo_thumb.png"), "logo.png")
CARDS = [
 ("@Announcements", card(PINK, "📢  CREW NEWS", "Trades v2 is live",
   "The trade form was more hassle than it needed to be, so it's gone.\n\n"
   f"▸ **Post your trade** in {TR}, any way you like. The bot opens a thread for offers.\n"
   f"▸ **Talk trades** in {TC}.\n▸ **Read the rules:** they now live in {RU}.")),
 ("@Rideouts", card(PURPLE, "🏍️  RIDEOUT", "Friday rideout",
   f"Bring a bike that can hold formation and jump in {RVC} before we roll out.\n\nPress **✅ I'm in** and you'll get a ping 30 minutes before.",
   [("When", f"<t:{fri}:F>\n<t:{fri}:R>", True), ("Where", "BLS · Chicago\nMeet at the docks", True), ("Host", "showtime", True)])),
 ("@Polls", card(AMBER, "🗳️  CREW VOTE", "Crew battles: yes or no?",
   "Other crews keep asking for a DPGS crew battle. Vote below. The poll closes in 2 days and staff will post the result here.")),
 ("@everyone", card(RED, "⚠️  HEADS UP", "Scam warning",
   "Someone is DMing members pretending to be DPGS staff and asking to \"check\" their bikes.\n\n"
   "▸ **Staff never ask for your items or your password.**\n▸ Got a DM like this? Screenshot it and send it to a Higher Up.\n"
   "▸ Always trade through the in-game trade pop-up.")),
]
RULES = card(PINK, "📕  SERVER RULES", "Follow these and you'll never hear from staff",
   "**1 · Respect the crew.** Banter's fine. Bullying, slurs and hate aren't.\n**2 · Keep it clean.** No NSFW, gore or shock content.\n"
   f"**3 · Don't spam.** No floods or mass pings.\n**4 · Right channel, right thing.** Trades in {TR}, clips in {MED}.\n"
   "**5 · No scams.** Always use the in-game trade pop-up.\n**6 · No advertising** without staff OK.\n"
   "**7 · Keep private stuff private.**\n**8 · One account each.**\n**9 · Follow Discord's and Roblox's rules.**",
   [("If you break them", "⚠️ Warning › 🔇 Timeout › 👢 Kick › 🔨 Ban\n-# Scams, hate, NSFW and leaks skip straight to a ban.", False)],
   footer="DPGS · Being here means you agree to these")
TRADES = card(PINK, "💱  TRADES", "How trading works here",
   "**1 ·** Post what you've got and what you want, any way you like.\n**2 ·** The bot opens a thread on your post: offers go there.\n"
   "**3 ·** Deal done? Press **✅ Done**. Posting again replaces your old listing.\n\n"
   f"-# 1 post an hour · chat in {TC} · always use the in-game trade pop-up · 🚩 Report anything dodgy",
   footer="DPGS · Listings clear after 7 days")
ROLES = card(PINK, "🔔  PING ROLES", "Choose what you get pinged for",
   "Tap a button to turn a ping on, tap again to turn it off. Only you see the reply.\n\n"
   "📢 **Announcements** · crew news and updates\n🏍️ **Rideouts** · rideout times and reminders\n🗳️ **Polls** · crew votes\n"
   "🎉 **Giveaways** · new giveaways\n⚔️ **Battles** · battle call-outs\n💱 **Trades** · big trade drops",
   footer="DPGS · Alerts always reach everyone")
i = discord.Intents.none(); i.guilds = i.members = True; c = discord.Client(intents=i)
@c.event
async def on_ready():
    try:
        g = c.get_guild(int(os.environ["GUILD_ID"])); me = discord.utils.get(g.members, name="blackichan69")
        await me.send("# 🧼 Clean card style: preview\nNothing in the server has changed. No banners. Every card has the same build: "
            "a small label, a bold title, short lines, the **3D logo as a thumbnail**, a coloured strip for the type, and the same footer.\n"
            "-# The @role above each card is what it would ping. Those roles don't exist yet.")
        await me.send("**Animated icon, slowed down** (about 2.9 s per loop instead of 2):",
                      file=discord.File(os.path.join(K, "dpgs_icon_animated.gif"), "dpgs_icon_animated.gif"))
        await me.send("## /announce: the four types")
        for ping, e in CARDS:
            v = discord.utils.MISSING
            if "RIDEOUT" in e.author.name:
                v = discord.ui.View(); v.add_item(discord.ui.Button(label="I'm in · 7", emoji="✅", style=discord.ButtonStyle.success, disabled=True))
                v.add_item(discord.ui.Button(label="Maybe · 2", emoji="🤔", disabled=True))
            await me.send(f"**{ping}**", embed=e, view=v, file=logo())
            if "VOTE" in e.author.name:
                p = discord.Poll("Should DPGS take on other crews in crew battles?", duration=dt.timedelta(hours=48))
                for t, em in (("Yes, run them weekly", "🔥"), ("Yes, now and then", "👍"), ("No, keep it to rideouts", "🏍️")): p.add_answer(text=t, emoji=em)
                await me.send(poll=p)
        await me.send("## The same style on the server's other cards")
        await me.send(embed=RULES, file=logo())
        v = discord.ui.View(); v.add_item(discord.ui.Button(label="Open the trade-log guide", emoji="🧾", disabled=True))
        await me.send(embed=TRADES, file=logo())
        rv = discord.ui.View()
        for lab, em in (("Announcements", "📢"), ("Rideouts", "🏍️"), ("Polls", "🗳️"), ("Giveaways", "🎉"), ("Battles", "⚔️"), ("Trades", "💱")):
            rv.add_item(discord.ui.Button(label=lab, emoji=em, style=discord.ButtonStyle.secondary, disabled=True))
        await me.send(embed=ROLES, view=rv, file=logo())
        await me.send("-# The self-roles card above is how 🔔・roles would look: one tap per ping role. "
                      "Map, welcome, battles, activity check and suggestions would follow the same pattern.")
        print("sent")
    finally:
        await c.close()
asyncio.run(c.start(os.environ["INSPECT_BOT_TOKEN"]))
