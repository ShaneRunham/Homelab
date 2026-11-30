import asyncio, os, json, datetime as dt, discord
from zoneinfo import ZoneInfo
from dotenv import load_dotenv; load_dotenv(os.path.expanduser("~/homelab/inspect-bot/.env"))
E = json.load(open(os.path.expanduser("~/homelab/inspect-bot/assets/brand/emoji/ids.json")))
C = lambda i: f"<#{i}>"; TR, RU, TC, RVC = C(000000000000000000), C(000000000000000000), C(000000000000000000), C(000000000000000000)
fri = int(dt.datetime(2026, 12, 4, 21, 0, tzinfo=ZoneInfo("Europe/London")).timestamp())
NEWS = (f"# {E['dpgs']} Trades v2 is live!\n[**@Announcements**]\n\n"
    "The trade form was more hassle than it needed to be, so it's gone. **From today:**\n\n"
    f"- {E['dpgs_1']} **Post your trade** in {TR}, any way you like.\n  - The bot opens a thread on your post for offers.\n"
    f"- {E['dpgs_2']} **Talk trades** in {TC}, not in the listings.\n"
    f"- {E['dpgs_3']} **Read the rules:** they now live in {RU}.\n\n"
    "Always trade through the in-game trade pop-up. **Never hand a bike over first.** 🤝\n\n"
    f"## {E['dpgs_new']} Resources:\n- How trading works: {TR} (pinned)\n- Server rules: {RU}")
EVENT = (f"# 🏍️ Friday Rideout!\n[**@Rideouts**]\n\n"
    f"We're rolling out <t:{fri}:F>, that's **<t:{fri}:R>**.\n\n"
    "- 📍 **Where:** BLS · Chicago, meet at the docks\n- 🏁 **Host:** showtime\n"
    f"- 🎙️ **Voice:** {RVC}\n  - Be in voice 10 minutes before we roll.\n\n"
    f"Bring a bike that can hold formation. **Rideout rules apply.** {E['dpgs_live']}\n\n"
    f"React {E['dpgs_yes']} if you're coming!")
i = discord.Intents.none(); i.guilds = i.members = True; c = discord.Client(intents=i)
@c.event
async def on_ready():
    try:
        g = c.get_guild(int(os.environ["GUILD_ID"])); me = discord.utils.get(g.members, name="blackichan69")
        await me.send("# BLS-style announcements: preview\nNothing in the server has changed. In the server these post **under the staff member's own name and pfp**, "
                      "and channel links show as plain **#trades** (DMs add the server name in front).\n-# Example 1 · news:")
        await me.send(NEWS)
        await me.send("-# Example 2 · rideout:")
        m = await me.send(EVENT)
        try: await m.add_reaction(discord.PartialEmoji.from_str(E["dpgs_yes"]))
        except discord.HTTPException: pass
        print("sent")
    finally:
        await c.close()
asyncio.run(c.start(os.environ["INSPECT_BOT_TOKEN"]))
