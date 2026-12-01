"""Levels (2026-11-30, Shane: replaces the Arcane bot; plan and previews in this session).

XP: 15-25 per message (at most once a minute), 10 per minute in voice with another unmuted person, +50 for a clip
or photo post in #📸・media (up to 3 a day). Nothing in #🤖・bot-cmds or #🪤・trap; bots never earn.
The level curve is Arcane's/MEE6's (5n² + 50n + 100 XP from level n to n+1), so levels carry over: seed_from_arcane()
reads Arcane's "has reached level N" posts and starts each member at the highest one.
/rank: a Rider Level card (rankcard.py), only you see it, with a Share button. /leaderboard: top 10, only you see it.
LEVELS=silent counts XP and answers /rank and /leaderboard but posts nothing (running alongside Arcane).
LEVELS=on also posts level-ups in #🤖・bot-cmds (held back while the Arcane bot is still in the server, so members
don't get two), gives the level badge roles to everyone who qualifies (once, on switch-on), and gives the level badge roles (no colour, one at a time) and posts the
week's top 3 riders in #🗨・main-chat on Sundays at 19:00 UK. State: levels.json (gitignored). Buttons: "lv:share:<uid>".
"""
from __future__ import annotations

import datetime as dt
import io
import json
import logging
import os
import random
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import discord

import cards
import media
from announce import EMOJI

FILE = Path(__file__).resolve().parent / "levels.json"
UK = ZoneInfo("Europe/London")
NO_XP = ("bot-cmds", "trap")
MSG_XP, MSG_COOLDOWN, VOICE_XP, MEDIA_XP, MEDIA_PER_DAY = (15, 25), 60, 10, 50, 3
BADGES = [(5, "🔰 Rookie Rider"), (10, "🛞 Street Rider"), (20, "🔥 Road Veteran"), (30, "👑 Road Legend")]
WEEKLY_AT = (6, 19)  # Sunday, 19:00 UK
LEVEL_CH, WEEKLY_CH = "bot-cmds", "main-chat"
log = logging.getLogger("inspect-bot.levels")


def mode() -> str:
    return os.environ.get("LEVELS", "off")


# --- the curve (Arcane/MEE6) ---------------------------------------------------------------
def need(level: int) -> int:
    """XP to go from this level to the next."""
    return 5 * level * level + 50 * level + 100


def total_for(level: int) -> int:
    return sum(need(n) for n in range(level))


def level_of(xp: int) -> tuple[int, int, int]:
    """(level, xp into this level, xp this level needs)."""
    lv = 0
    while xp >= need(lv):
        xp -= need(lv)
        lv += 1
    return lv, xp, need(lv)


def badge_for(level: int) -> int:
    """Index into BADGES of the badge this level earns, or -1."""
    return max((i for i, (lv, _) in enumerate(BADGES) if level >= lv), default=-1)


def short(n: int) -> str:
    return f"{n:,}" if n < 1000 else f"{n / 1000:.1f}k".replace(".0k", "k")


def plain(name: str) -> str:
    return re.sub(r"\s*\(@[^)]*\)\s*$", "", name) or name


def bare(name: str) -> str:
    """Leaderboard name: no (@RobloxUser) and no decorative emoji or symbols, so lines fit on a phone."""
    import unicodedata
    keep = "".join(ch for ch in plain(name) if unicodedata.category(ch)[0] in "LNZP" and ch not in "\u200d")
    return re.sub(r"\s+", " ", keep).strip(" ·-_") or plain(name)


def arcane_here(g) -> bool:
    return any(m.bot and m.name.lower().startswith("arcane") for m in g.members)


def channel_name(ch) -> str:
    base = ch.parent if isinstance(ch, discord.Thread) and ch.parent else ch
    return getattr(base, "name", "").split("・")[-1]


# --- the feature ------------------------------------------------------------------------------
class Levels:
    def __init__(self, bot):
        self.bot = bot
        self.st = json.loads(FILE.read_text()) if FILE.exists() else {}
        for k, v in (("xp", {}), ("week", {}), ("week_start", time.time()), ("media_day", {}), ("badge_roles", []),
                     ("seeded", False), ("weekly_done", ""), ("badges_synced", False), ("daily", {})):
            self.st.setdefault(k, v)
        self.last: dict[int, float] = {}
        self.dirty = False

    def save(self, force=False):
        if not (self.dirty or force):
            return
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, indent=1))
        tmp.replace(FILE)
        self.dirty = False

    def xp(self, uid: int) -> int:
        return self.st["xp"].get(str(uid), 0)

    async def add(self, member: discord.Member, amount: int, why: str):
        before = level_of(self.xp(member.id))[0]
        self.st["xp"][str(member.id)] = self.xp(member.id) + amount
        self.st["week"][str(member.id)] = self.st["week"].get(str(member.id), 0) + amount
        day = self.st["daily"].setdefault(dt.datetime.now(UK).date().isoformat(), {})
        day[str(member.id)] = day.get(str(member.id), 0) + amount
        self.dirty = True
        after = level_of(self.xp(member.id))[0]
        if after > before and mode() == "on":
            await self.level_up(member, after)

    # --- earning ---------------------------------------------------------------------------
    def recent(self, uid: int, days: int = 30) -> int:
        """XP earned in the last `days` days (kept for 35), for the activity check report."""
        since = (dt.datetime.now(UK).date() - dt.timedelta(days=days - 1)).isoformat()
        return sum(d.get(str(uid), 0) for day, d in self.st.get("daily", {}).items() if day >= since)

    def counting_since(self) -> str | None:
        return min(self.st.get("daily", {}), default=None)

    async def on_message(self, message: discord.Message):
        if mode() not in ("silent", "on") or message.author.bot or message.webhook_id:
            return
        m = message.author
        if not isinstance(m, discord.Member) or channel_name(message.channel) in NO_XP:
            return
        now = time.time()
        if now - self.last.get(m.id, 0) >= MSG_COOLDOWN:
            self.last[m.id] = now
            await self.add(m, random.randint(*MSG_XP), "message")
        if media.Media.is_media(message.channel):
            content, files, stickers = media.parts(message)
            if media.kind(content, files, stickers) in ("photo", "video", "clip"):
                today = dt.datetime.now(UK).date().isoformat()
                day, n = self.st["media_day"].get(str(m.id), ["", 0])
                n = n if day == today else 0
                if n < MEDIA_PER_DAY:
                    self.st["media_day"][str(m.id)] = [today, n + 1]
                    await self.add(m, MEDIA_XP, "media")

    async def tick(self, g: discord.Guild):
        """Every minute: voice XP, the Sunday post, and a save."""
        if mode() not in ("silent", "on"):
            return
        for vc in g.voice_channels:
            if g.afk_channel and vc.id == g.afk_channel.id:
                continue
            live = [m for m in vc.members if not m.bot and m.voice and not (m.voice.self_mute or m.voice.mute
                                                                             or m.voice.self_deaf or m.voice.deaf)]
            if len(live) >= 2:
                for m in live:
                    await self.add(m, VOICE_XP, "voice")
        if mode() == "on" and not self.st["badges_synced"] and len(self.badge_roles(g)) == len(BADGES):
            done = 0
            for uid, xp in list(self.st["xp"].items()):
                m = g.get_member(int(uid))
                if m and not m.bot:
                    try:
                        if await self.sync_badge(m, level_of(xp)[0]):
                            done += 1
                    except discord.HTTPException as e:
                        log.warning("levels: badge sync for %s failed: %s", m, e)
            self.st["badges_synced"] = True
            self.dirty = True
            log.info("levels: badges given to %s members on switch-on", done)
        now = dt.datetime.now(UK)
        stamp = now.date().isoformat()
        keep = (now.date() - dt.timedelta(days=35)).isoformat()
        for day in [d for d in self.st["daily"] if d < keep]:
            del self.st["daily"][day]
        if (now.weekday(), now.hour) == WEEKLY_AT and self.st["weekly_done"] != stamp:
            self.st["weekly_done"] = stamp
            if mode() == "on":
                await self.post_weekly(g, now)
            self.st["week"], self.st["week_start"] = {}, time.time()
            self.dirty = True
        self.save()

    # --- posting (LEVELS=on) -----------------------------------------------------------------
    def channel(self, g, name):
        return next((c for c in g.text_channels if c.name.split("・")[-1] == name), None)

    def badge_roles(self, g) -> list:
        if len(self.st["badge_roles"]) != len(BADGES) or not all(g.get_role(i) for i in self.st["badge_roles"]):
            found = [discord.utils.get(g.roles, name=name) for _, name in BADGES]
            if all(found):
                self.st["badge_roles"] = [r.id for r in found]
                self.dirty = True
        return [g.get_role(i) for i in self.st["badge_roles"]] if self.st["badge_roles"] else []

    async def sync_badge(self, member: discord.Member, level: int) -> str | None:
        roles = self.badge_roles(member.guild)
        if not roles or not all(roles):
            return None
        want = badge_for(level)
        have = [r for r in roles if r in member.roles]
        target = roles[want] if want >= 0 else None
        if have == ([target] if target else []):
            return None
        if have:
            await member.remove_roles(*have, reason="Level badge changed")
        if target:
            await member.add_roles(target, reason=f"Level {level} badge")
        return target.name if target and target not in have else None

    async def level_up(self, member: discord.Member, level: int):
        try:
            new = await self.sync_badge(member, level)
        except discord.HTTPException as e:
            log.warning("levels: badge for %s failed: %s", member, e)
            new = None
        ch = self.channel(member.guild, LEVEL_CH)
        if ch and not arcane_here(member.guild):
            text = f"{EMOJI['dpgs_up']} **{plain(member.display_name)}** reached **level {level}**"
            if new:
                text += f" · **{new}** unlocked"
            await ch.send(text, allowed_mentions=discord.AllowedMentions.none())
        log.info("levels: %s reached level %s", member, level)

    async def post_weekly(self, g: discord.Guild, now: dt.datetime):
        top = self.ranked(g, self.st["week"])[:3]
        ch = self.channel(g, WEEKLY_CH)
        if not top or not ch:
            return
        start = dt.datetime.fromtimestamp(self.st["week_start"], UK)
        e = cards.house(cards.AMBER, "🏆 TOP RIDERS THIS WEEK", f"Week of {start:%-d %b} to {now:%-d %b}",
                        "\n".join(f"{medal} **{plain(m.display_name)}** · {x:,} XP" for medal, (m, x) in zip("🥇🥈🥉", top))
                        + "\n\n-# Chat, voice and clips all count. A new week starts now.")
        await ch.send(embed=e, allowed_mentions=discord.AllowedMentions.none())

    # --- commands ---------------------------------------------------------------------------
    def ranked(self, g: discord.Guild, table: dict) -> list[tuple[discord.Member, int]]:
        rows = [(g.get_member(int(u)), x) for u, x in table.items()]
        return sorted([(m, x) for m, x in rows if m and not m.bot and x > 0], key=lambda r: -r[1])

    def position(self, g, uid: int) -> tuple[int, int]:
        rows = self.ranked(g, self.st["xp"])
        pos = next((k for k, (m, _) in enumerate(rows, 1) if m.id == uid), len(rows) + 1)
        return pos, sum(1 for m in g.members if not m.bot)

    async def card(self, member: discord.Member) -> bytes:
        total = self.xp(member.id)
        lv, into, need_ = level_of(total)
        pos, riders = self.position(member.guild, member.id)
        b = badge_for(lv)
        badge = BADGES[b][1].split(" ", 1)[1].upper() if b >= 0 else None
        avatar = await member.display_avatar.replace(size=512, format="png").read()
        from rankcard import rank_card
        return rank_card(avatar, plain(member.display_name), lv, into, need_, pos, riders, total, badge,
                         self.st["week"].get(str(member.id), 0))

    async def rank(self, interaction: discord.Interaction, member: discord.Member | None = None):
        member = member or interaction.user
        await interaction.response.defer(ephemeral=True, thinking=True)
        png = await self.card(member)
        v = None
        if member.id == interaction.user.id:
            v = discord.ui.View()
            v.add_item(discord.ui.Button(label="Share", emoji="📣", custom_id=f"lv:share:{member.id}"))
        await interaction.followup.send(file=discord.File(io.BytesIO(png), "rank.png"), view=v, ephemeral=True)

    async def leaderboard(self, interaction: discord.Interaction):
        g = interaction.guild
        rows = self.ranked(g, self.st["xp"])[:10]
        marks = ["🥇", "🥈", "🥉"] + [EMOJI[f"dpgs_{n}"] for n in range(4, 10)] + ["🔟"]
        lines = [f"{marks[k]} **{bare(m.display_name)}** · {level_of(x)[0]} · {short(x)}" for k, (m, x) in enumerate(rows)]
        pos, _ = self.position(g, interaction.user.id)
        e = cards.house(cards.PINK, "🏆 LEADERBOARD", "Top riders of all time",
                        ("-# level · XP\n" + "\n".join(lines) if lines else "Nobody has XP yet.")
                        + f"\n\n-# You: #{pos} · `/rank` for your card")
        await interaction.response.send_message(embed=e, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("lv:share:"):
            return False
        if str(interaction.user.id) != cid.split(":")[2]:
            await interaction.response.send_message("That's someone else's card.", ephemeral=True)
            return True
        await interaction.response.defer()
        png = await self.card(interaction.user)
        await interaction.channel.send(f"{plain(interaction.user.display_name)}'s rider level:",
                                       file=discord.File(io.BytesIO(png), "rank.png"),
                                       allowed_mentions=discord.AllowedMentions.none())
        return True

    # --- carry Arcane levels over -------------------------------------------------------------
    async def seed_from_arcane(self, g: discord.Guild) -> dict[int, int]:
        """Highest "has reached level N" Arcane posted per member → start them at that level's XP (never lowers)."""
        best: dict[int, int] = {}
        for ch in g.text_channels:
            if not ch.permissions_for(g.me).read_message_history:
                continue
            async for m in ch.history(limit=None):
                if m.author.bot and m.author.name.lower().startswith("arcane"):
                    hit = re.search(r"<@!?(\d+)>.*?level \**(\d+)", m.content or "")
                    if hit:
                        best[int(hit[1])] = max(best.get(int(hit[1]), 0), int(hit[2]))
        for uid, lv in best.items():
            self.st["xp"][str(uid)] = max(self.xp(uid), total_for(lv))
        self.st["seeded"] = True
        self.save(force=True)
        return best
