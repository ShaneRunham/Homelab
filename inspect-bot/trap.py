"""Spam trap (2026-11-30, Shane: replaces the Honeypot bot). #🪤・trap is a channel nobody should post in.

Anyone who isn't staff (Higher Ups and above) and posts there is banned with their last hour of messages wiped across
the server, then unbanned straight away ("softban"): a spam bot is gone with its spam, and a real member whose account
was hijacked can come back once it's secured. TRAP_MODE=ban keeps them banned instead. They get a short DM first (if
their DMs are open), and staff get a log card in the report channel. Bots and webhooks are ignored.
Off unless TRAP=on. Needs Ban Members (server-wide) for the bot.
"""
from __future__ import annotations

import logging
import os

import discord

import stafflog

from suggestions import STAFF_FLOOR

CHANNEL = "trap"
WIPE_SECONDS = 3600
RED = 0xE5484D
log = logging.getLogger("inspect-bot.trap")


def enabled() -> bool:
    return os.environ.get("TRAP", "off") == "on"


def keep_banned() -> bool:
    return os.environ.get("TRAP_MODE", "softban") == "ban"


def is_trap(ch) -> bool:
    return isinstance(ch, discord.TextChannel) and (ch.name.endswith("・" + CHANNEL) or ch.name == CHANNEL)


def is_staff(member) -> bool:
    if not isinstance(member, discord.Member):
        return False
    floor = discord.utils.get(member.guild.roles, name=STAFF_FLOOR)
    return member.guild_permissions.administrator or bool(floor and member.top_role >= floor)


def should_catch(message) -> bool:
    return (enabled() and is_trap(message.channel) and not message.author.bot and not message.webhook_id
            and isinstance(message.author, discord.Member) and not is_staff(message.author))


def snippet(text: str) -> str:
    """What they posted, links defused so the log can't be clicked through."""
    t = (text or "(no text)").replace("http", "hxxp").replace("@", "@​")
    return t[:300] + ("…" if len(t) > 300 else "")


class Trap:
    def __init__(self, bot, report_channel):
        self.bot, self.report_channel = bot, report_channel  # report_channel(guild) -> channel or None

    async def on_message(self, message: discord.Message):
        if not should_catch(message):
            return
        m, g = message.author, message.guild
        if not g.me.guild_permissions.ban_members:
            log.warning("trap: %s posted in #trap but I can't ban (no Ban Members)", m)
            return
        joined = f"<t:{int(m.joined_at.timestamp())}:R>" if m.joined_at else "?"
        try:
            await m.send(f"🪤 You posted in the spam trap in **{g.name}**, so you've been removed and your recent "
                         "messages deleted. If your account was hacked, change your password and turn on 2FA."
                         + ("" if keep_banned() else " You can rejoin afterwards."))
        except discord.HTTPException:
            pass
        try:
            await g.ban(m, delete_message_seconds=WIPE_SECONDS, reason="Posted in #trap (spam trap)")
            if not keep_banned():
                await g.unban(m, reason="Spam trap softban: messages wiped, free to rejoin")
            done = "Banned" if keep_banned() else "Removed (softban)"
        except discord.HTTPException as e:
            log.warning("trap: couldn't ban %s: %s", m, e)
            done = f"⚠️ Couldn't remove them: {e}"
        log.info("trap: %s %s", done, m)
        if getattr(self.bot, "summary", None):
            self.bot.summary.bump("trap")
        ch = await stafflog.target(self.bot, g, "trap")
        if ch:
            e = discord.Embed(colour=RED, title=f"🪤 Spam trap · {m}"[:256], description=f">>> {snippet(message.content)}")
            e.add_field(name="Who", value=f"{m.mention} · `{m.id}`").add_field(
                name="Account made", value=f"<t:{int(m.created_at.timestamp())}:R>").add_field(name="Joined", value=joined)
            e.add_field(name="Done", value=f"{done}; last hour of messages wiped", inline=False)
            e.timestamp = discord.utils.utcnow()
            await ch.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
