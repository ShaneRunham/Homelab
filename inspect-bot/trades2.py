"""Trades v2 (2026-11-29, Shane; plan in trades-v2-plan.md). Members just type their trade in #💱・trades.

Each post gets a public thread named from what they wrote ("Jason, Terri · Jdot") with ✅ Done (poster or staff) and
🚩 Report (to #🧾・trade-log). A member's newest post replaces their older open one (old post deleted, old thread closed
with a link). Posts clear after 7 days. A Discord reply to a listing typed in the main channel is moved into that
listing's thread by webhook (same name and avatar). Staff (Higher Ups and above) get two message apps:
"Move to trades-chat" and "Remove listing". Chat goes in #💬・trades-chat. 1 h slowmode is a channel setting.
Off unless TRADES2=on. Needs Message Content intent, and in #💱・trades: Create Public Threads, Manage Threads,
Manage Messages, Add Reactions for the bot. State: trades2.json (gitignored). Buttons: "t2:<action>:<post id>".
"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

import discord

from suggestions import STAFF_FLOOR

FILE = Path(__file__).resolve().parent / "trades2.json"
CHAT, LOG = "trades-chat", "trade-log"
EXPIRE_DAYS, DAY = 7, 86400
HOOK = "DPGS Trades"
PINK, RED, GREY = 0xFF286E, 0xE5484D, 0x5C5F66
LEAD = re.compile(r"^(?:(?:trading|tradin|trades?|selling|buying|swapping|swap|wts|wtb|lf|looking\s+for|has|have|"
                  r"got|wants?)\b[\s:,.\-–—]*)+", re.I)
log = logging.getLogger("inspect-bot.trades2")


def enabled() -> bool:  # read when used: bot.py loads .env after importing this module
    return os.environ.get("TRADES2", "off") == "on"


def public_name() -> str:
    return os.environ.get("TRADES_CHANNEL", "trades")


# --- state and rules ------------------------------------------------------------
def load() -> dict:
    return json.loads(FILE.read_text()) if FILE.exists() else {"posts": {}}


def save(st: dict):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    tmp.replace(FILE)


def clean(line: str) -> str:
    s = re.sub(r"<a?:\w+:\d+>|<[@#&!]+\d+>|https?://\S+", "", line)  # custom emoji, mentions, links
    s = re.sub(r"[*_~`|>#]", "", s).strip(" -•·:\t")
    s = LEAD.sub("", s)
    return re.sub(r"\s+", " ", s).strip(" ,-•·:")


def thread_name(content: str, author: str) -> str:
    """"Jason, Terri · Jdot" from the post. A header line like "Trading" is skipped and the list under it joined."""
    raw = [l for l in (content or "").splitlines() if l.strip()]
    lines = [clean(l) for l in raw]
    kept = [l for l in lines if l]
    if not kept:
        text = "Trade"
    elif lines[0]:
        text = lines[0]
    else:  # first line was only "Trading" / "LF": use the list under it
        text = ", ".join(kept)
    tail = f" · {author}"
    room = 100 - len(tail)
    if len(text) > room:
        text = text[:room - 1].rstrip(" ,") + "…"
    return text + tail


def done_name(name: str) -> str:
    return ("✅ " + name)[:100]


def open_posts(st: dict, uid: int) -> list[dict]:
    return [p for p in st["posts"].values() if p["by"] == uid and p["status"] == "open"]


def due(st: dict, now: float) -> list[dict]:
    """Open or done posts older than 7 days, still in the channel."""
    return [p for p in st["posts"].values() if p["status"] in ("open", "done") and now - p["at"] >= EXPIRE_DAYS * DAY]


# --- display -----------------------------------------------------------------------
def starter_text(p: dict) -> str:
    return (f"💬 **Offers here or in DMs.**\n<@{p['by']}>, press **✅ Done** when it's sorted.\n"
            f"-# Clears <t:{int(p['at'] + EXPIRE_DAYS * DAY)}:R> · always use the in-game trade pop-up")


def starter_view(p: dict) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    closed = p["status"] != "open"
    v.add_item(discord.ui.Button(label="Done", emoji="✅", style=discord.ButtonStyle.success,
                                 custom_id=f"t2:done:{p['msg']}", disabled=closed))
    v.add_item(discord.ui.Button(label="Report", emoji="🚩", style=discord.ButtonStyle.secondary,
                                 custom_id=f"t2:report:{p['msg']}"))
    return v


class ReportForm(discord.ui.Modal, title="Report this trade"):
    def __init__(self, box: "Trades2", key: str):
        super().__init__(timeout=900)
        self.box, self.key = box, key
        self.why = discord.ui.TextInput(label="What's wrong?", style=discord.TextStyle.paragraph, min_length=5,
                                        max_length=400, placeholder="e.g. Took my bike and left the game")
        self.add_item(self.why)

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.report(interaction, self.key, self.why.value.strip())


class RemoveForm(discord.ui.Modal, title="Remove listing"):
    def __init__(self, box: "Trades2", message: discord.Message):
        super().__init__(timeout=900)
        self.box, self.message = box, message
        self.why = discord.ui.TextInput(label="Why? (they get this in a DM)", max_length=200,
                                        placeholder="e.g. Not a bike or quad / Scam report / Off-topic")
        self.add_item(self.why)

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.remove(interaction, self.message, self.why.value.strip())


# --- the feature -------------------------------------------------------------------
class Trades2:
    def __init__(self, bot: discord.Client):
        self.bot = bot
        self.st = load()
        self.hooks: dict[int, discord.Webhook] = {}

    def channel(self, g: discord.Guild, suffix: str):
        return next((c for c in g.text_channels if c.name.endswith("・" + suffix) or c.name == suffix), None)

    def is_staff(self, member) -> bool:
        if not isinstance(member, discord.Member):
            return False
        floor = discord.utils.get(member.guild.roles, name=STAFF_FLOOR)
        return member.guild_permissions.administrator or bool(floor and member.top_role >= floor)

    def is_board(self, ch) -> bool:
        return isinstance(ch, discord.TextChannel) and (ch.name.endswith("・" + public_name()) or ch.name == public_name())

    async def hook(self, ch: discord.TextChannel) -> discord.Webhook:
        if ch.id not in self.hooks:
            found = next((h for h in await ch.webhooks() if h.name == HOOK and h.user == self.bot.user), None)
            self.hooks[ch.id] = found or await ch.create_webhook(name=HOOK, reason="Trades: move messages")
        return self.hooks[ch.id]

    async def repost(self, target, member, message: discord.Message, note: str, thread=None):
        """Copy a member's message into target (a channel, or a thread of it) under their name and avatar."""
        hook = await self.hook(target.parent if isinstance(target, discord.Thread) else target)
        files = [await a.to_file() for a in message.attachments[:10]]
        text = (message.content or "")[:1900]
        kw = {"thread": target} if isinstance(target, discord.Thread) else {}
        await hook.send(f"{text}\n-# {note}".strip(), username=member.display_name[:80],
                        avatar_url=member.display_avatar.url, files=files,
                        allowed_mentions=discord.AllowedMentions.none(), **kw)

    async def close_thread(self, g, p, name=None, lock=False):
        t = g.get_thread(p["thread"]) or await self.bot.fetch_channel(p["thread"])
        kw = {"archived": True, "locked": lock}
        if name:
            kw["name"] = name
        await t.edit(**kw)

    async def delete_post(self, g, p):
        ch = g.get_channel(p["channel"])
        try:
            await ch.get_partial_message(p["msg"]).delete()
        except discord.NotFound:
            pass

    # --- new messages ----------------------------------------------------------
    async def on_message(self, message: discord.Message):
        if not enabled() or message.author.bot or not self.is_board(message.channel):
            return
        if message.type not in (discord.MessageType.default, discord.MessageType.reply):
            return
        if not isinstance(message.author, discord.Member) or self.is_staff(message.author):
            return
        try:
            ref = message.reference.message_id if message.reference else None
            if ref and str(ref) in self.st["posts"]:
                await self.move_reply(message, self.st["posts"][str(ref)])
            else:
                await self.new_post(message)
        except Exception:
            log.exception("trades2: message %s failed", message.id)

    async def new_post(self, message: discord.Message):
        g, m = message.guild, message.author
        name = thread_name(message.content, m.display_name)
        thread = await message.create_thread(name=name, auto_archive_duration=4320, reason="Trade listing")
        p = {"msg": message.id, "channel": message.channel.id, "thread": thread.id, "by": m.id, "name": name,
             "at": message.created_at.timestamp(), "status": "open", "reports": []}
        starter = await thread.send(starter_text(p), view=starter_view(p),
                                    allowed_mentions=discord.AllowedMentions(users=[m]))
        p["starter"] = starter.id
        older = open_posts(self.st, m.id)
        self.st["posts"][str(message.id)] = p
        save(self.st)
        for o in older:  # newest post replaces the older one
            o["status"] = "replaced"
            save(self.st)
            await self.delete_post(g, o)
            try:
                old = g.get_thread(o["thread"]) or await self.bot.fetch_channel(o["thread"])
                await old.send(f"🔁 {m.display_name} posted a newer trade: {thread.mention}")
                await self.close_thread(g, o)
                await thread.send(f"-# Offers on their last post: {old.mention}")
            except discord.HTTPException:
                pass
        log.info("trades2: %s posted %s", m.display_name, name)

    async def move_reply(self, message: discord.Message, p: dict):
        g = message.guild
        thread = g.get_thread(p["thread"]) or await self.bot.fetch_channel(p["thread"])
        if thread.archived:
            await thread.edit(archived=False)
        await self.repost(thread, message.author, message, "moved from the channel")
        await thread.add_user(message.author)
        await message.delete()

    async def catch_up(self, g: discord.Guild):
        """Thread any posts made while the bot was off (last 50 messages)."""
        if not enabled():
            return
        ch = self.channel(g, public_name())
        if not ch:
            return
        missed = [m async for m in ch.history(limit=50)
                  if str(m.id) not in self.st["posts"] and not m.author.bot and not m.flags.has_thread
                  and m.type in (discord.MessageType.default, discord.MessageType.reply)
                  and m.created_at.timestamp() > discord.utils.utcnow().timestamp() - EXPIRE_DAYS * DAY]
        for m in reversed(missed):
            if isinstance(m.author, discord.Member):
                await self.on_message(m)

    # --- deletes and leaves -------------------------------------------------------------
    async def on_post_deleted(self, g, msg_id: int):
        p = self.st["posts"].get(str(msg_id))
        if not p or p["status"] not in ("open", "done"):
            return
        p["status"] = "deleted"
        save(self.st)
        try:
            await self.close_thread(g, p)
        except discord.HTTPException:
            pass

    async def on_member_left(self, member):
        for p in open_posts(self.st, member.id):
            p["status"] = "left"
            save(self.st)
            try:
                await self.delete_post(member.guild, p)
                await self.close_thread(member.guild, p)
            except discord.HTTPException:
                pass

    # --- buttons -------------------------------------------------------------------
    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("t2:"):
            return False
        _, action, key = cid.split(":")
        p = self.st["posts"].get(key)
        try:
            if not p:
                await interaction.response.send_message("This trade isn't on the board any more.", ephemeral=True)
            elif action == "done":
                await self.done(interaction, p)
            elif action == "report":
                if interaction.user.id in p["reports"]:
                    await interaction.response.send_message("You've already reported this one. Staff have it.",
                                                            ephemeral=True)
                else:
                    await interaction.response.send_modal(ReportForm(self, key))
        except Exception:
            log.exception("trades2: %s failed", cid)
            if not interaction.response.is_done():
                await interaction.response.send_message("Something went wrong. Try again in a minute.", ephemeral=True)
        return True

    async def done(self, interaction, p):
        if interaction.user.id != p["by"] and not self.is_staff(interaction.user):
            return await interaction.response.send_message("Only the person who posted it (or staff) can do that.",
                                                            ephemeral=True)
        if p["status"] != "open":
            return await interaction.response.send_message("It's already closed.", ephemeral=True)
        p["status"] = "done"
        save(self.st)
        await interaction.response.edit_message(view=starter_view(p))
        g = interaction.guild
        await interaction.channel.send("✅ Sorted, thread closed. Nice one.")
        try:
            await g.get_channel(p["channel"]).get_partial_message(p["msg"]).add_reaction("✅")
        except discord.HTTPException:
            pass
        await self.close_thread(g, p, name=done_name(p["name"]))

    async def report(self, interaction, key, why):
        p = self.st["posts"][key]
        p["reports"].append(interaction.user.id)
        save(self.st)
        g = interaction.guild
        ch = self.channel(g, LOG)
        if ch:
            e = discord.Embed(colour=RED, title=f"🚩 Trade report · {p['name']}"[:256], description=f"**Reason:** {why}")
            e.add_field(name="Trade by", value=f"<@{p['by']}>").add_field(name="Reported by",
                                                                          value=interaction.user.mention)
            e.timestamp = discord.utils.utcnow()
            v = discord.ui.View()
            v.add_item(discord.ui.Button(label="Open the thread", emoji="🧵",
                                         url=f"https://discord.com/channels/{g.id}/{p['thread']}"))
            await ch.send(embed=e, view=v, allowed_mentions=discord.AllowedMentions.none())
        await interaction.response.send_message("🚩 Thanks, staff have been told. Don't hand anything over until "
                                                "it's sorted.", ephemeral=True)

    # --- staff apps ---------------------------------------------------------------
    async def staff_gate(self, interaction, message) -> bool:
        if not self.is_staff(interaction.user):
            await interaction.response.send_message("Only Higher Ups and above can do that.", ephemeral=True)
            return False
        if not self.is_board(message.channel):
            await interaction.response.send_message(f"That only works on messages in 💱・{public_name()}.",
                                                    ephemeral=True)
            return False
        return True

    async def move_to_chat(self, interaction: discord.Interaction, message: discord.Message):
        if not await self.staff_gate(interaction, message):
            return
        g = interaction.guild
        chat = self.channel(g, CHAT)
        member = message.author if isinstance(message.author, discord.Member) else g.get_member(message.author.id)
        if not chat or not member:
            return await interaction.response.send_message("Can't find trades-chat or that member.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.repost(chat, member, message, f"moved from 💱・{public_name()}")
        p = self.st["posts"].get(str(message.id))
        if p and p["status"] in ("open", "done"):
            p["status"] = "moved"
            save(self.st)
        await message.delete()
        if p:
            try:
                await self.close_thread(g, p)
            except discord.HTTPException:
                pass
        await interaction.followup.send(f"Moved to {chat.mention}.", ephemeral=True)

    async def open_remove(self, interaction: discord.Interaction, message: discord.Message):
        if await self.staff_gate(interaction, message):
            await interaction.response.send_modal(RemoveForm(self, message))

    async def remove(self, interaction, message: discord.Message, why: str):
        g = interaction.guild
        p = self.st["posts"].get(str(message.id))
        if p:
            p["status"], p["removed"] = "removed", why
            save(self.st)
        await message.delete()
        if p:
            try:
                await self.close_thread(g, p, lock=True)
            except discord.HTTPException:
                pass
        try:
            await message.author.send(f"🛡️ Your trade post in **{g.name}** was removed by staff.\n**Why:** {why}\n"
                                      "-# Think that's wrong? Message a Higher Up.")
            told = "They've been sent a DM."
        except discord.HTTPException:
            told = "Their DMs are closed."
        ch = self.channel(g, LOG)
        if ch:
            e = discord.Embed(colour=GREY, title=f"🛡️ Listing removed · {message.author.display_name}"[:256],
                              description=f"**Why:** {why}\n\n>>> {(message.content or '(no text)')[:900]}")
            e.set_footer(text=f"Removed by {interaction.user.display_name}")
            e.timestamp = discord.utils.utcnow()
            await ch.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
        await interaction.response.send_message(f"Removed. {told}", ephemeral=True)

    # --- hourly ---------------------------------------------------------------------
    async def tick(self, g):
        if not enabled():
            return
        for p in due(self.st, discord.utils.utcnow().timestamp()):
            was = p["status"]
            p["status"] = "expired" if was == "open" else "cleared"
            save(self.st)
            try:
                await self.delete_post(g, p)
                await self.close_thread(g, p, name=None if was == "done" else ("⌛ " + p["name"])[:100])
            except discord.HTTPException:
                log.warning("trades2: couldn't clear %s", p["msg"])
