"""Monthly activity check (2026-11-29, Shane). Replaces staff posting activity checks by hand.

First Sunday of each month at 19:00 UK the bot posts a card in #🎯・activity-check with @everyone and a
✅ I'm active button (a live "x/y checked in" count). Day 4: a DM reminder to everyone who hasn't pressed it.
Day 7: the card closes and a report goes to #🧪・bot-testing: ✅ checked in / ❌ didn't / ⚫ missed this one and the
last one too, with a 📨 Nudge button that DMs the ❌s. Only the button counts (not chat or voice). Higher Ups and
above are exempt, as are bots and anyone who joined after the check opened. The bot never kicks or removes roles.
Off unless CHECKINS=on in .env. State: checkins.json (gitignored). Buttons: "ck:<action>:<number>".
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import discord

import stafflog

from cards import house
from suggestions import STAFF_FLOOR

FILE = Path(__file__).resolve().parent / "checkins.json"
CHANNEL, REPORT = "activity-check", "bot-testing"  # renamed from bot-report 2026-11-30
UK = ZoneInfo("Europe/London")
POST_HOUR, REMIND_DAYS, OPEN_DAYS = 19, 4, 7
PINK, GREY = 0xFF286E, 0x5C5F66
log = logging.getLogger("inspect-bot.checkin")


def enabled() -> bool:  # read when used: bot.py loads .env after importing this module
    return os.environ.get("CHECKINS", "off") == "on"


# --- state and rules ------------------------------------------------------------
def load() -> dict:
    return json.loads(FILE.read_text()) if FILE.exists() else {"next": 1, "checks": {}}


def save(st: dict):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(FILE)


def due_month(now: dt.datetime) -> str | None:
    """'YYYY-MM' if a check should open at this moment (first Sunday of the month, from 19:00 UK), else None."""
    uk = now.astimezone(UK)
    if uk.weekday() == 6 and uk.day <= 7 and uk.hour >= POST_HOUR:
        return uk.strftime("%Y-%m")
    return None


def current(st: dict) -> dict | None:
    return next((c for c in st["checks"].values() if not c.get("closed")), None)


def previous(st: dict, c: dict) -> dict | None:
    older = [x for x in st["checks"].values() if x["n"] < c["n"] and x.get("closed")]
    return max(older, key=lambda x: x["n"]) if older else None


def sort_out(st: dict, c: dict) -> tuple[list[int], list[int], list[int]]:
    """(checked in, missed, missed this one AND the one before) among the members who had to check in."""
    done = [u for u in c["eligible"] if u in c["in"]]
    missed = [u for u in c["eligible"] if u not in c["in"]]
    prev = previous(st, c)
    twice = [u for u in missed if prev and u in prev["eligible"] and u not in prev["in"]]
    return done, missed, twice


def bar(done: int, total: int, n: int = 12) -> str:
    k = round(n * done / total) if total else 0
    return "▰" * k + "▱" * (n - k)


def card(c: dict) -> discord.Embed:
    """House card (cards.py): count, progress bar, countdown."""
    done, total = len(set(c["in"]) & set(c["eligible"])), len(c["eligible"])
    ends = int(c["opened"] + OPEN_DAYS * 86400)
    if c.get("closed"):
        return house(GREY, "🎯 ACTIVITY CHECK", "Closed",
                     f"**{done}/{total}** riders checked in\n{bar(done, total)}\n\nThanks, see you next month.")
    return house(PINK, "🎯 ACTIVITY CHECK", "Still riding with DPGS?",
                 f"Press **✅ I'm active** to stay on the roster.\n\n**{done}/{total}** checked in\n"
                 f"{bar(done, total)}\n\n⏳ Closes <t:{ends}:R>",
                 footer="DPGS · Higher Ups and above don't need to check in · DM reminder on day 4")


def card_view(c: dict) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="I'm active", emoji="✅", style=discord.ButtonStyle.success,
                                 custom_id=f"ck:in:{c['n']}", disabled=bool(c.get("closed"))))
    return v


def names(g: discord.Guild, ids: list[int], xp=None) -> str:
    """Mentions, with each member's XP from the last 30 days when xp (uid -> int) is given, busiest first."""
    if xp:
        ids = sorted(ids, key=lambda u: -xp(u))
    out = []
    for u in ids:
        m = g.get_member(u)
        tag = m.mention if m else f"<@{u}> (left)"
        out.append(f"{tag} · {xp(u):,} XP" if xp else tag)
    return (", " if not xp else "\n").join(out) or "nobody"


# --- the feature -------------------------------------------------------------------
class Checkins:
    def __init__(self, bot: discord.Client):
        self.bot = bot
        self.st = load()

    def channel(self, g: discord.Guild, suffix: str):
        return next((c for c in g.text_channels if c.name.endswith("・" + suffix) or c.name == suffix), None)

    def is_staff(self, member) -> bool:
        floor = discord.utils.get(member.guild.roles, name=STAFF_FLOOR)
        return member.guild_permissions.administrator or bool(floor and member.top_role >= floor)

    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("ck:"):
            return False
        _, action, n = cid.split(":")
        try:
            c = self.st["checks"].get(n)
            if action == "in":
                await self.check_in(interaction, c)
            elif action == "nudge":
                await self.nudge(interaction, c)
        except Exception:
            log.exception("checkin: %s failed", cid)
            if not interaction.response.is_done():
                await interaction.response.send_message("Something went wrong. Try again in a minute.", ephemeral=True)
        return True

    async def check_in(self, interaction, c):
        say = lambda t: interaction.response.send_message(t, ephemeral=True)  # noqa: E731
        u = interaction.user
        if not c or c.get("closed"):
            return await say("This activity check has closed.")
        if self.is_staff(u):
            return await say("Higher Ups and above don't need to check in. 👍")
        if u.id in c["in"]:
            return await say("You're already checked in. ✅")
        c["in"].append(u.id)
        save(self.st)
        await interaction.response.edit_message(embed=card(c), view=card_view(c),
                                                allowed_mentions=discord.AllowedMentions.none())
        await interaction.followup.send("✅ You're checked in. Thanks!", ephemeral=True)

    async def open(self, g: discord.Guild, month: str):
        ch = self.channel(g, CHANNEL)
        if not ch:
            return log.warning("checkin: no #%s channel", CHANNEL)
        if not ch.permissions_for(g.me).mention_everyone:
            log.warning("checkin: no Mention @everyone in #%s, posting without a ping", CHANNEL)
        n = self.st["next"]
        eligible = [m.id for m in g.members if not m.bot and not self.is_staff(m)]
        c = {"n": n, "month": month, "opened": discord.utils.utcnow().timestamp(), "eligible": eligible, "in": []}
        msg = await ch.send("@everyone", embed=card(c), view=card_view(c),
                            allowed_mentions=discord.AllowedMentions(everyone=True))
        c.update(msg=msg.id, channel=ch.id)
        self.st["checks"][str(n)] = c
        self.st["next"] = n + 1
        save(self.st)
        log.info("checkin: opened #%s for %s (%d riders)", n, month, len(eligible))

    async def remind(self, g, c):
        link = f"https://discord.com/channels/{g.id}/{c['channel']}/{c['msg']}"
        v = discord.ui.View()
        v.add_item(discord.ui.Button(label="Go to the activity check", emoji="🎯", url=link))
        for u in [u for u in c["eligible"] if u not in c["in"]]:
            m = g.get_member(u)
            if m:
                try:
                    await m.send(f"👋 Quick one: you haven't done this month's **{g.name}** activity check yet. "
                                 "Press **✅ I'm active** to stay on the roster. It closes in 3 days.", view=v)
                except discord.HTTPException:
                    pass
        c["reminded"] = True
        save(self.st)

    async def close(self, g, c):
        c["closed"] = True
        save(self.st)
        ch = g.get_channel(c["channel"])
        try:
            msg = await ch.fetch_message(c["msg"])
            await msg.edit(embed=card(c), view=card_view(c), allowed_mentions=discord.AllowedMentions.none())
        except (discord.HTTPException, AttributeError):
            log.warning("checkin: couldn't close the card for #%s", c["n"])
        rep = await stafflog.target(self.bot, g, "activity")
        if not rep:
            return
        done, missed, twice = sort_out(self.st, c)
        lv = getattr(self.bot, "levels", None)
        xp = lv.recent if lv and lv.counting_since() else None
        e = discord.Embed(colour=PINK if missed else 0x30A46C,
                          title=f"🎯 Activity check {c['month']}: {len(done)}/{len(c['eligible'])} checked in",
                          description=f"**✅ Checked in ({len(done)})**\n{names(g, done, xp)}\n\n"
                                      f"**❌ Didn't check in ({len(missed)})**\n{names(g, missed, xp)}"[:4000])
        if twice:
            e.add_field(name=f"⚫ Missed this one and last month's too ({len(twice)})", value=names(g, twice, xp)[:1000],
                        inline=False)
        since = f" XP = last 30 days (counted since {lv.counting_since()})." if xp else ""
        e.set_footer(text="Only the button counts. Higher Ups and above are left out. The bot doesn't kick anyone." + since)
        v = discord.ui.View(timeout=None)
        if missed:
            v.add_item(discord.ui.Button(label=f"Nudge the {len(missed)} who missed it", emoji="📨",
                                         custom_id=f"ck:nudge:{c['n']}"))
        await rep.send(embed=e, view=v, allowed_mentions=discord.AllowedMentions.none())

    async def nudge(self, interaction, c):
        if not self.is_staff(interaction.user):
            return await interaction.response.send_message("Only Higher Ups and above can do that.", ephemeral=True)
        if not c or c.get("nudged"):
            return await interaction.response.send_message("They've already been nudged.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        g, sent = interaction.guild, 0
        _, missed, _ = sort_out(self.st, c)
        for u in missed:
            m = g.get_member(u)
            if m:
                try:
                    await m.send(f"👋 You missed the **{g.name}** activity check this month. Still riding with us? "
                                 "Message a Higher Up so you stay on the roster.")
                    sent += 1
                except discord.HTTPException:
                    pass
        c["nudged"] = True
        save(self.st)
        await interaction.followup.send(f"📨 Nudged {sent} of {len(missed)} (the rest have DMs closed or left).",
                                        ephemeral=True)

    async def tick(self, g):
        """Hourly: open this month's check when it's due, remind on day 4, close on day 7."""
        if not enabled():
            return
        now = discord.utils.utcnow()
        c = current(self.st)
        if c:
            age = now.timestamp() - c["opened"]
            if age >= OPEN_DAYS * 86400:
                await self.close(g, c)
            elif age >= REMIND_DAYS * 86400 and not c.get("reminded"):
                await self.remind(g, c)
            return
        month = due_month(now)
        if month and month not in {x["month"] for x in self.st["checks"].values()}:
            await self.open(g, month)
