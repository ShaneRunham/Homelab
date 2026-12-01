"""Mod log (2026-11-30, Shane): posts to the 🛡️ Mod log thread in #🧾・staff-log (stafflog.py).

Logged: deleted messages (what they said, and who deleted them from the audit log), edited messages (before and
after), nickname changes made by people, kicks, bans and unbans (who and why), and members leaving.
Not logged (routine, or logged elsewhere): bots' own messages and actions, the bot's own clean-ups (media chat,
moved trade replies), and anything to do with the spam trap. Needs View Audit Log for the "who".
Only messages the bot saw while running (its memory) can be shown after they're deleted.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging

import discord

import stafflog

GREY, AMBER, RED, GREEN, BLUE = 0x5C5F66, 0xF5A524, 0xE5484D, 0x30A46C, 0x5865F2
SKIP_CHANNELS = ("trap",)
log = logging.getLogger("inspect-bot.modlog")


def quote(text: str, n: int = 900) -> str:
    t = (text or "").strip() or "(no text)"
    t = t.replace("@", "@​")
    return ">>> " + (t[:n] + "…" if len(t) > n else t)


def chan_name(ch) -> str:
    base = ch.parent if isinstance(ch, discord.Thread) and ch.parent else ch
    return getattr(base, "name", "").split("・")[-1]


class ModLog:
    def __init__(self, bot):
        self.bot = bot

    async def post(self, g, embed):
        th = await stafflog.target(self.bot, g, "mod")
        if th:
            embed.timestamp = embed.timestamp or discord.utils.utcnow()
            await th.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    async def who(self, g, action, target_id: int, within: int = 20, check=None):
        """(user, reason) of the newest matching audit entry in the last few seconds, or (None, None)."""
        if not g.me.guild_permissions.view_audit_log:
            return None, None
        await asyncio.sleep(1.5)  # the audit log lags the event a little
        cutoff = discord.utils.utcnow() - dt.timedelta(seconds=within)
        try:
            async for e in g.audit_logs(limit=8, action=action):
                if e.created_at < cutoff:
                    break
                if getattr(e.target, "id", None) == target_id and (check is None or check(e)):
                    return e.user, e.reason
        except discord.HTTPException:
            pass
        return None, None

    # --- messages -------------------------------------------------------------------------------
    async def on_delete(self, payload: discord.RawMessageDeleteEvent):
        m = payload.cached_message
        g = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
        if not g or not m or m.author.bot or m.webhook_id or chan_name(m.channel) in SKIP_CHANNELS:
            return
        by, _ = await self.who(g, discord.AuditLogAction.message_delete, m.author.id, within=60,
                               check=lambda e: getattr(getattr(e.extra, "channel", None), "id", None) == m.channel.id)
        if by and by.id == self.bot.user.id:
            return  # the bot's own clean-ups (media chat, moved trade replies)
        e = discord.Embed(colour=RED, title="🗑️ Message deleted", description=quote(m.content))
        e.add_field(name="Author", value=f"{m.author.mention} · `{m.author.id}`")
        e.add_field(name="Where", value=m.channel.mention)
        e.add_field(name="Deleted by", value=by.mention if by else "themselves")
        if m.attachments:
            e.add_field(name="Files", value="\n".join(a.filename for a in m.attachments)[:300], inline=False)
        e.set_footer(text=f"Sent {m.created_at:%d %b %H:%M} UTC")
        await self.post(g, e)

    async def on_edit(self, before: discord.Message, after: discord.Message):
        g = after.guild
        if not g or after.author.bot or after.webhook_id or before.content == after.content \
                or chan_name(after.channel) in SKIP_CHANNELS:
            return
        e = discord.Embed(colour=AMBER, title="✏️ Message edited", url=after.jump_url)
        e.add_field(name="Before", value=quote(before.content, 480), inline=False)
        e.add_field(name="After", value=quote(after.content, 480), inline=False)
        e.add_field(name="Author", value=f"{after.author.mention} · `{after.author.id}`").add_field(
            name="Where", value=after.channel.mention)
        await self.post(g, e)

    # --- members ----------------------------------------------------------------------------------
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.nick == after.nick or after.bot:
            return
        by, _ = await self.who(after.guild, discord.AuditLogAction.member_update, after.id)
        if by and by.bot:
            return  # Bloxlink / DPGS HQ renames
        e = discord.Embed(colour=BLUE, title="🏷️ Nickname changed",
                          description=f"{after.mention}\n**{before.nick or before.name}** → **{after.nick or after.name}**")
        e.add_field(name="Changed by", value=by.mention if by and by.id != after.id else "themselves")
        await self.post(after.guild, e)

    async def on_member_remove(self, member: discord.Member):
        if member.bot:
            return
        g = member.guild
        by, reason = await self.who(g, discord.AuditLogAction.kick, member.id)
        if by and by.id == self.bot.user.id:
            return
        banned, _ = await self.who(g, discord.AuditLogAction.ban, member.id, within=30)
        if banned:
            return  # logged by on_ban (or the spam trap)
        if by and getattr(self.bot, "summary", None):
            self.bot.summary.bump("kicks")
        e = discord.Embed(colour=RED if by else GREY, title="👢 Kicked" if by else "🚪 Left",
                          description=f"{member.mention} · `{member.id}` · {member}")
        if by:
            e.add_field(name="By", value=by.mention).add_field(name="Reason", value=reason or "none given")
        if member.joined_at:
            e.set_footer(text=f"Joined {member.joined_at:%d %b %Y}")
        await self.post(g, e)

    async def on_ban(self, g: discord.Guild, user):
        by, reason = await self.who(g, discord.AuditLogAction.ban, user.id)
        if (by and by.id == self.bot.user.id) or (reason or "").startswith("Posted in #trap"):
            return  # the spam trap logs its own
        if getattr(self.bot, "summary", None):
            self.bot.summary.bump("bans")
        e = discord.Embed(colour=RED, title="🔨 Banned", description=f"{user.mention} · `{user.id}` · {user}")
        e.add_field(name="By", value=by.mention if by else "unknown").add_field(name="Reason", value=reason or "none given")
        await self.post(g, e)

    async def on_unban(self, g: discord.Guild, user):
        by, reason = await self.who(g, discord.AuditLogAction.unban, user.id)
        if by and by.id == self.bot.user.id:
            return
        e = discord.Embed(colour=GREEN, title="✅ Unbanned", description=f"{user.mention} · `{user.id}` · {user}")
        e.add_field(name="By", value=by.mention if by else "unknown").add_field(name="Reason", value=reason or "none given")
        await self.post(g, e)
