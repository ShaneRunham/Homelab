"""Trades v2 (2026-11-29, Shane; plan in trades-v2-plan.md). Members just type their trade in #💱・trades.

Each post gets a public thread named from what they wrote ("Jason, Terri · Jdot") with ✅ Done (poster or staff) and
🚩 Report (to #🧾・trade-log). A member's newest post replaces their older open one (old post deleted, old thread closed
with a link). Posts clear after 7 days. A Discord reply to a listing typed in the main channel is moved into that
listing's thread by webhook (same name and avatar). Staff (Higher Ups and above) get two message apps:
"Move to trades-chat" and "Remove listing". Chat goes in #💬・trades-chat. 1 h slowmode is a channel setting.
Off unless TRADES2=on. Needs Message Content intent, and in #💱・trades: Create Public Threads, Manage Threads,
Manage Messages, Add Reactions for the bot. State: trades2.json (gitignored). Buttons: "t2:<action>:<post id>".

Trades v3 (2026-11-30, Shane; trades-v3-plan.md). New listings ("v3" posts) get 🤝 Traded with someone (one line per
trade, the listing stays open; the other person confirms), ✅ All gone (closes) and 🚩 Report. Confirmed trades earn
trader ranks (traderank.py). Reports carry both Roblox names (Bloxlink), when, a screenshot, and staff ✅ Uphold
(freezes the member's count, removes their rank) / ✖️ Dismiss. Staff listings get threads too. Editing a listing
renames its thread a minute after the last edit (Discord allows 2 renames per 10 minutes). Staff member menu
"Trade ban" toggles the ⛔ Trade banned role (blocked in #trades by a channel override). Old listings keep ✅ Done.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path

import aiohttp
import discord

import stafflog

import traderank as tr
from nicknames import roblox_username
from suggestions import STAFF_FLOOR

FILE = Path(__file__).resolve().parent / "trades2.json"
CHAT, LOG = "trades-chat", "trade-log"
EXPIRE_DAYS, DAY = 7, 86400
HOOK = "DPGS Trades"
PINK, RED, GREY, UPHELD = 0xFF286E, 0xE5484D, 0x5C5F66, 0x8B1E2D
BLS_SUPPORT = "https://bikelifesociety.com/support"
RENAME_WAIT = 60  # seconds after the last edit
LEAD = re.compile(r"^(?:(?:trading|tradin|trades?|selling|buying|swapping|swap|wts|wtb|lf|looking\s+for|has|have|"
                  r"got|wants?)\b[\s:,.\-–—]*)+", re.I)
log = logging.getLogger("inspect-bot.trades2")


def enabled() -> bool:  # read when used: bot.py loads .env after importing this module
    return os.environ.get("TRADES2", "off") == "on"


def public_name() -> str:
    return os.environ.get("TRADES_CHANNEL", "trades")


# --- state and rules ------------------------------------------------------------
def load() -> dict:
    st = json.loads(FILE.read_text()) if FILE.exists() else {"posts": {}}
    for k, v in (("trades", []), ("reports", {}), ("frozen", {}), ("tier_roles", []), ("ban_role", None)):
        st.setdefault(k, v)
    return st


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
    author = re.sub(r"\s*\(@[^)]*\)\s*$", "", author) or author  # "Jdot (@Jscott12230)" -> "Jdot"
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
def starter_text(p: dict, badge: str | None = None) -> str:
    clears = int(p['at'] + EXPIRE_DAYS * DAY)
    if not p.get("v3"):
        return (f"💬 **Offers here or in DMs.**\n<@{p['by']}>, press **✅ Done** when it's sorted.\n"
                f"-# Clears <t:{clears}:R> · always use the in-game trade pop-up")
    return ((f"{badge}\n" if badge else "") +
            f"💬 **Offers here or in DMs.**\n<@{p['by']}>, press **🤝 Traded with someone** for each trade, "
            "**✅ All gone** when it's all sold.\n"
            f"-# 📸 Screenshot the offer screen before you accept · never hand a bike over first · clears <t:{clears}:R>")


def starter_view(p: dict) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    closed = p["status"] != "open"
    if p.get("v3"):
        v.add_item(discord.ui.Button(label="Traded with someone", emoji="🤝", style=discord.ButtonStyle.primary,
                                     custom_id=f"t2:trade:{p['msg']}", disabled=closed))
    v.add_item(discord.ui.Button(label="All gone" if p.get("v3") else "Done", emoji="✅",
                                 style=discord.ButtonStyle.success, custom_id=f"t2:done:{p['msg']}", disabled=closed))
    v.add_item(discord.ui.Button(label="Report", emoji="🚩", style=discord.ButtonStyle.secondary,
                                 custom_id=f"t2:report:{p['msg']}"))
    return v


def trade_text(t: dict, counts: str | None = None) -> str:
    who = f"<@{t['a']}> ↔ <@{t['b']}>" + (f" · {t['what']}" if t.get("what") else "")
    if t["status"] == "pending":
        return f"🤝 **Trade** · {who}\n-# Waiting for <@{t['b']}> to confirm · counts once both sides confirm"
    if t["status"] == "confirmed":
        return f"✅ **Trade confirmed** · {who}" + (f"\n-# {counts}" if counts else "")
    if t["status"] == "declined":
        return f"✖️ **Not confirmed** · {who}\n-# <@{t['b']}> says this trade didn't happen, so it doesn't count."
    return f"⌛ **Not confirmed in time** · {who}\n-# Nobody confirmed within {tr.CONFIRM_HOURS} h, so it doesn't count."


def trade_view(t: dict) -> discord.ui.View | None:
    if t["status"] != "pending":
        return None
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Confirm trade", emoji="✅", style=discord.ButtonStyle.success,
                                 custom_id=f"t2:ok:{t['id']}"))
    v.add_item(discord.ui.Button(label="Didn't happen", emoji="✖️", style=discord.ButtonStyle.secondary,
                                 custom_id=f"t2:no:{t['id']}"))
    return v


def report_view(g_id: int, thread_id: int, rid: str | None) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Open the thread", emoji="🧵",
                                 url=f"https://discord.com/channels/{g_id}/{thread_id}"))
    if rid:
        v.add_item(discord.ui.Button(label="Uphold", emoji="✅", style=discord.ButtonStyle.danger,
                                     custom_id=f"t2:up:{rid}"))
        v.add_item(discord.ui.Button(label="Dismiss", emoji="✖️", style=discord.ButtonStyle.secondary,
                                     custom_id=f"t2:dis:{rid}"))
    return v


class TradeForm(discord.ui.Modal, title="Who did you trade with?"):
    def __init__(self, box: "Trades2", key: str):
        super().__init__(timeout=900)
        self.box, self.key = box, key
        self.who = discord.ui.UserSelect(placeholder="Pick the member", min_values=1, max_values=1, required=True)
        self.add_item(discord.ui.Label(text="Who did you trade with?", component=self.who))
        self.what = discord.ui.TextInput(label="What was traded? (optional)", required=False, max_length=80,
                                         placeholder="e.g. Jason for a Terri")
        self.add_item(self.what)

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.log_trade(interaction, self.key, self.who.values[0], self.what.value.strip())


class ReportForm(discord.ui.Modal, title="Report this trade"):
    def __init__(self, box: "Trades2", key: str):
        super().__init__(timeout=900)
        self.box, self.key = box, key
        self.why = discord.ui.TextInput(label="What's wrong?", style=discord.TextStyle.paragraph, min_length=5,
                                        max_length=400, placeholder="e.g. Took my bike and left the game")
        self.add_item(self.why)
        self.when = discord.ui.TextInput(label="When did it happen?", required=False, max_length=60,
                                         placeholder="e.g. today about 8pm")
        self.add_item(self.when)
        self.shot = discord.ui.FileUpload(required=False, min_values=0, max_values=1)
        self.add_item(discord.ui.Label(text="Screenshot (optional)", component=self.shot,
                                       description="The offer screen or the chat"))

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.report(interaction, self.key, self.why.value.strip(), self.when.value.strip(),
                              list(self.shot.values or []))


class UpholdForm(discord.ui.Modal, title="Uphold this report"):
    def __init__(self, box: "Trades2", rid: str, default_id: int | None):
        super().__init__(timeout=900)
        self.box, self.rid = box, rid
        kw = {"default_values": [discord.Object(default_id, type=discord.User)]} if default_id else {}
        self.who = discord.ui.UserSelect(placeholder="Who broke the rules?", min_values=1, max_values=1,
                                         required=True, **kw)
        self.add_item(discord.ui.Label(text="Who broke the rules?", component=self.who,
                                       description="Their count is frozen and any trader rank removed"))
        self.note = discord.ui.TextInput(label="What did you find?", max_length=300,
                                         placeholder="e.g. Scam confirmed: he left mid-trade")
        self.add_item(self.note)

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.uphold(interaction, self.rid, self.who.values[0], self.note.value.strip())


class BanForm(discord.ui.Modal):
    def __init__(self, box: "Trades2", member: discord.Member, lift: bool):
        super().__init__(title=("Lift trade ban" if lift else "Trade ban")[:45], timeout=900)
        self.box, self.member, self.lift = box, member, lift
        self.why = discord.ui.TextInput(label="Why? (logged; they get it in a DM)", max_length=300,
                                        placeholder="e.g. Sorted with BLS support" if lift else
                                        "e.g. Scammed a member / BLS trade-banned")
        self.add_item(self.why)

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.set_ban(interaction, self.member, self.lift, self.why.value.strip())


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
        self.renames: dict[str, asyncio.Task] = {}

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
        if not isinstance(message.author, discord.Member):
            return
        try:
            ref = message.reference.message_id if message.reference else None
            if ref and str(ref) in self.st["posts"]:
                if not self.is_staff(message.author):  # staff replies stay where they are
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
             "at": message.created_at.timestamp(), "status": "open", "reports": [], "v3": True}
        starter = await thread.send(starter_text(p, self.badge(g, m.id)), view=starter_view(p),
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
            if action in ("ok", "no"):
                t = next((t for t in self.st["trades"] if t["id"] == key), None)
                await self.answer_trade(interaction, t, action == "ok")
            elif action in ("up", "dis"):
                await self.review(interaction, key, action == "up")
            elif not p:
                await interaction.response.send_message("This trade isn't on the board any more.", ephemeral=True)
            elif action == "done":
                await self.done(interaction, p)
            elif action == "trade":
                await self.open_trade(interaction, p)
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

    async def roblox(self, g: discord.Guild, uid: int) -> str:
        """Their linked Roblox username for BLS tickets, or a note when Bloxlink doesn't know them."""
        if "BLOXLINK_API_KEY" not in os.environ:
            return "not linked"
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
                name = await roblox_username(s, g.id, uid)
            return f"`{name}`" if name else "not linked"
        except Exception as e:
            log.warning("trades2: Bloxlink lookup for %s failed: %s", uid, e)
            return "lookup failed"

    async def report(self, interaction, key, why, when="", shots=()):
        p = self.st["posts"][key]
        p["reports"].append(interaction.user.id)
        save(self.st)
        await interaction.response.defer(ephemeral=True, thinking=True)
        g = interaction.guild
        ch = await stafflog.target(self.bot, g, "trades")
        dupe = bool(re.search(r"\bdup", why, re.I))
        if ch:
            rid = str(max([int(k) for k in self.st["reports"]] + [0]) + 1)
            e = discord.Embed(colour=RED, title=f"🚩 Trade report · {p['name']}"[:256], description=f"**Reason:** {why}")
            e.add_field(name="Trade by", value=f"<@{p['by']}>\nRoblox: {await self.roblox(g, p['by'])}")
            e.add_field(name="Reported by", value=f"{interaction.user.mention}\nRoblox: "
                                                  f"{await self.roblox(g, interaction.user.id)}")
            if when:
                e.add_field(name="When", value=when[:200], inline=False)
            e.add_field(name="For a BLS ticket", inline=False,
                        value=f"Copy the Roblox names and the time into a ticket at {BLS_SUPPORT}. "
                              "BLS logs every trade, so that's enough for them to find it.")
            if dupe:
                e.add_field(name="♻️ Dupe mentioned", inline=False,
                            value="BLS amnesty: self-reported within 48 h, they keep their account.")
            e.timestamp = discord.utils.utcnow()
            files = []
            for a in list(shots)[:1]:
                try:
                    f = await a.to_file()
                    files.append(f)
                    if (a.content_type or "").startswith("image"):
                        e.set_image(url=f"attachment://{f.filename}")
                except discord.HTTPException as ex:
                    log.warning("trades2: couldn't copy the report screenshot: %s", ex)
            msg = await ch.send(embed=e, files=files, view=report_view(g.id, p["thread"], rid),
                                allowed_mentions=discord.AllowedMentions.none())
            self.st["reports"][rid] = {"post": key, "by": interaction.user.id, "against": p["by"], "why": why,
                                       "at": time.time(), "status": "open", "log": msg.id, "log_channel": ch.id}
            save(self.st)
        text = ("🚩 Thanks, staff have been told. Don't hand anything over until it's sorted.\n"
                f"**To get items back**, open a BLS support ticket: <{BLS_SUPPORT}>. Only BLS can return items.")
        if dupe:
            text += "\n-# ♻️ Duped bike? Report it to BLS within 48 h and you keep your account."
        await interaction.followup.send(text, ephemeral=True)

    # --- 🤝 trades and ranks -----------------------------------------------------------
    def frozen_at(self, uid: int) -> float | None:
        f = self.st["frozen"].get(str(uid))
        return f["at"] if f else None

    def stats(self, uid: int) -> tuple[int, int]:
        return tr.stats(self.st["trades"], uid, self.frozen_at(uid))

    def tier_roles(self, g: discord.Guild) -> list:
        """The rank roles by id (found by name the first time), lowest first."""
        if len(self.st["tier_roles"]) != len(tr.TIERS) or not all(g.get_role(i) for i in self.st["tier_roles"]):
            found = [discord.utils.get(g.roles, name=name) for name, _, _ in tr.TIERS]
            if all(found):
                self.st["tier_roles"] = [r.id for r in found]
                save(self.st)
        return [g.get_role(i) for i in self.st["tier_roles"]] if self.st["tier_roles"] else [None] * len(tr.TIERS)

    def ban_role(self, g: discord.Guild):
        r = g.get_role(self.st["ban_role"]) if self.st["ban_role"] else None
        if not r:
            r = discord.utils.get(g.roles, name=tr.BAN_ROLE)
            if r:
                self.st["ban_role"] = r.id
                save(self.st)
        return r

    def banned(self, member) -> bool:
        r = self.ban_role(member.guild)
        return bool(r and r in getattr(member, "roles", []))

    def badge(self, g: discord.Guild, uid: int) -> str | None:
        """"🟤 **Certi Trader** · 12 trades" for a ranked member, else None."""
        m = g.get_member(uid)
        held = [r for r in self.tier_roles(g) if r and m and r in m.roles]
        if not held:
            return None
        name = held[-1].name
        emo, _, rest = name.partition(" ")
        label = f"{emo} **{rest}**" if rest and not emo.isalnum() else f"**{name}**"
        return f"{label} · {self.stats(uid)[0]} trades"

    async def sync_rank(self, g: discord.Guild, uid: int) -> str | None:
        """Give the rank their numbers earn (only ever up). Returns the new rank's name when they moved up."""
        m = g.get_member(uid)
        roles = self.tier_roles(g)
        if not m or not all(roles) or self.banned(m) or str(uid) in self.st["frozen"]:
            return None
        want = tr.tier(*self.stats(uid))
        have = max((i for i, r in enumerate(roles) if r in m.roles), default=-1)
        if want <= have:
            return None
        await m.remove_roles(*[r for r in roles if r in m.roles], reason="Trader rank up")
        await m.add_roles(roles[want], reason="Trader rank: confirmed trades")
        return roles[want].name

    async def strip_ranks(self, member, why: str):
        rs = [r for r in self.tier_roles(member.guild) if r and r in member.roles]
        if rs:
            await member.remove_roles(*rs, reason=why)

    async def open_trade(self, interaction, p):
        if interaction.user.id != p["by"] and not self.is_staff(interaction.user):
            return await interaction.response.send_message("Only the person who posted it can log a trade on it.",
                                                            ephemeral=True)
        if p["status"] != "open":
            return await interaction.response.send_message("This listing is closed.", ephemeral=True)
        await interaction.response.send_modal(TradeForm(self, str(p["msg"])))

    def verified(self, m) -> bool:
        return any(r.name == "Verified" for r in getattr(m, "roles", []))

    async def log_trade(self, interaction, key, who, what):
        g, p = interaction.guild, self.st["posts"].get(key)
        a = g.get_member(p["by"]) if p else None
        b = g.get_member(who.id)
        problem = (None if p and p["status"] == "open" else "This listing is closed.") or \
            ("Pick the other person, not the person who posted it." if b and b.id == p["by"] else None) or \
            ("They're not in the server." if not b else None) or ("Bots can't trade." if b.bot else None) or \
            ("Both of you need to be Verified for it to count." if not (self.verified(a) and self.verified(b)) else None) or \
            ("One of you is trade banned, so it can't count." if self.banned(a) or self.banned(b) else None) or \
            ("There's already a trade with them waiting to be confirmed here." if any(
                t["post"] == p["msg"] and t["b"] == b.id and t["status"] == "pending" for t in self.st["trades"]) else None)
        if problem:
            return await interaction.response.send_message(problem, ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        thread = g.get_thread(p["thread"]) or await self.bot.fetch_channel(p["thread"])
        if thread.archived:
            await thread.edit(archived=False)
        t = {"id": str(max([int(x["id"]) for x in self.st["trades"]] + [0]) + 1), "a": p["by"], "b": b.id,
             "what": what[:80], "post": p["msg"], "thread": thread.id, "at": time.time(), "status": "pending"}
        msg = await thread.send(trade_text(t), view=trade_view(t), allowed_mentions=discord.AllowedMentions(users=[b]))
        t["line"] = msg.id
        self.st["trades"].append(t)
        save(self.st)
        try:
            await thread.add_user(b)
        except discord.HTTPException:
            pass
        log.info("trades2: trade %s logged %s ↔ %s", t["id"], a, b)
        await interaction.followup.send(f"🤝 Logged. {b.display_name} just needs to tap **Confirm** in the thread.",
                                        ephemeral=True)

    async def answer_trade(self, interaction, t, yes: bool):
        if not t or t["status"] != "pending":
            return await interaction.response.send_message("That trade's already been answered.", ephemeral=True)
        if interaction.user.id != t["b"]:
            return await interaction.response.send_message(f"Only <@{t['b']}> can answer this one.", ephemeral=True)
        g = interaction.guild
        if yes and self.banned(interaction.user):
            return await interaction.response.send_message("You're trade banned, so it can't count.", ephemeral=True)
        t["status"], t["done_at"] = ("confirmed" if yes else "declined"), time.time()
        save(self.st)
        counts = None
        if yes:
            (ca, _), (cb, _) = self.stats(t["a"]), self.stats(t["b"])
            na, nb = (getattr(g.get_member(u), "display_name", "They") for u in (t["a"], t["b"]))
            counts = f"{na}: {ca} trade{'s' * (ca != 1)} · {nb}: {cb} trade{'s' * (cb != 1)}"
        await interaction.response.edit_message(content=trade_text(t, counts), view=None,
                                                 allowed_mentions=discord.AllowedMentions.none())
        log.info("trades2: trade %s %s", t["id"], t["status"])
        if yes:
            for uid in (t["a"], t["b"]):
                try:
                    new = await self.sync_rank(g, uid)
                except discord.HTTPException as e:
                    log.warning("trades2: rank for %s failed: %s", uid, e)
                    continue
                if new:
                    c, ppl = self.stats(uid)
                    m = g.get_member(uid)
                    await interaction.channel.send(f"{new.split(' ')[0]} **{m.display_name} is now a "
                                                   f"{new.partition(' ')[2] or new}**\n-# {c} trades with {ppl} different "
                                                   "people. Nice one.", allowed_mentions=discord.AllowedMentions.none())
                    log.info("trades2: %s ranked up to %s", m, new)

    async def expire_trades(self, g):
        now = time.time()
        for t in self.st["trades"]:
            if tr.expired(t, now):
                t["status"] = "expired"
                save(self.st)
                try:
                    th = g.get_thread(t["thread"]) or await self.bot.fetch_channel(t["thread"])
                    await th.get_partial_message(t["line"]).edit(content=trade_text(t), view=None,
                                                                 allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    pass

    def profile(self, g: discord.Guild, member) -> str:
        c, ppl = self.stats(member.id)
        badge = self.badge(g, member.id)
        rank = badge.split(" · ")[0] if badge else "no rank yet"
        lines = [f"**{member.display_name}** · {rank}", f"{c} confirmed trade{'s' * (c != 1)} · {ppl} different "
                 f"{'person' if ppl == 1 else 'people'}"]
        nxt = tr.next_step(c, ppl)
        f = self.st["frozen"].get(str(member.id))
        if f:
            lines.append(f"-# ⛔ Count frozen after an upheld report (<t:{int(f['at'])}:d>). Talk to a Higher Up.")
        elif self.banned(member):
            lines.append("-# ⛔ Trade banned. Talk to a Higher Up.")
        elif nxt:
            lines.append(f"**Next:** {nxt}")
        upheld = sum(1 for r in self.st["reports"].values() if r.get("status") == "upheld" and r.get("fault") == member.id)
        lines.append(f"-# Trades count when both sides confirm. The same two people count once a day. "
                     f"Reports upheld: {upheld}")
        return "\n".join(lines)

    # --- report review (staff) ------------------------------------------------------------
    async def review(self, interaction, rid: str, uphold: bool):
        r = self.st["reports"].get(rid)
        if not self.is_staff(interaction.user):
            return await interaction.response.send_message("Only Higher Ups and above can do that.", ephemeral=True)
        if not r or r["status"] != "open":
            return await interaction.response.send_message("That report's already been handled.", ephemeral=True)
        if uphold:
            return await interaction.response.send_modal(UpholdForm(self, rid, r.get("against")))
        r["status"], r["by_staff"] = "dismissed", interaction.user.id
        save(self.st)
        e = interaction.message.embeds[0]
        e.colour = discord.Colour(GREY)
        e.add_field(name=f"✖️ Dismissed by {interaction.user.display_name}", value="Nothing changes for either member.",
                    inline=False)
        await interaction.response.edit_message(embed=e, view=report_view(interaction.guild.id,
                                                self.st["posts"][r["post"]]["thread"], None))

    async def uphold(self, interaction, rid: str, who, note: str):
        r = self.st["reports"][rid]
        if r["status"] != "open":
            return await interaction.response.send_message("That report's already been handled.", ephemeral=True)
        g = interaction.guild
        r.update(status="upheld", by_staff=interaction.user.id, fault=who.id, note=note)
        self.st["frozen"][str(who.id)] = {"at": time.time(), "why": note, "report": rid}
        save(self.st)
        m = g.get_member(who.id)
        if m:
            await self.strip_ranks(m, f"Upheld trade report {rid}")
        c, _ = self.stats(who.id)
        e = interaction.message.embeds[0]
        e.colour = discord.Colour(UPHELD)
        e.add_field(name=f"✅ Upheld by {interaction.user.display_name}", inline=False,
                    value=f"{note}\n<@{who.id}>'s trader rank removed, count frozen at {c}.")
        e.set_footer(text="Shows on their /trades · run Trade ban on them if they shouldn't trade here")
        await interaction.response.edit_message(embed=e, view=report_view(g.id, self.st["posts"][r["post"]]["thread"],
                                                                           None))
        log.info("trades2: report %s upheld against %s by %s", rid, who, interaction.user)

    # --- ⛔ trade ban (staff member menu) ---------------------------------------------------
    async def open_ban(self, interaction, member):
        if not self.is_staff(interaction.user):
            return await interaction.response.send_message("Only Higher Ups and above can do that.", ephemeral=True)
        if not self.ban_role(interaction.guild):
            return await interaction.response.send_message(f"The {tr.BAN_ROLE} role is missing.", ephemeral=True)
        await interaction.response.send_modal(BanForm(self, member, lift=self.banned(member)))

    async def set_ban(self, interaction, member, lift: bool, why: str):
        g, role = interaction.guild, self.ban_role(interaction.guild)
        if lift:
            await member.remove_roles(role, reason=f"Trade ban lifted by {interaction.user}: {why}")
        else:
            await member.add_roles(role, reason=f"Trade ban by {interaction.user}: {why}")
            await self.strip_ranks(member, "Trade banned")
        try:
            await member.send((f"✅ Your trade ban in **{g.name}** has been lifted.\n**Why:** {why}") if lift else
                              (f"⛔ You've been blocked from trading in **{g.name}** by staff.\n**Why:** {why}\n"
                               "-# Think that's wrong? Message a Higher Up."))
            told = "They've been sent a DM."
        except discord.HTTPException:
            told = "Their DMs are closed."
        ch = await stafflog.target(self.bot, g, "trades")
        if ch:
            e = discord.Embed(colour=GREY if lift else UPHELD,
                              title=f"{'✅ Trade ban lifted' if lift else '⛔ Trade banned'} · {member.display_name}"[:256],
                              description=f"**Why:** {why}")
            e.add_field(name="Roblox", value=await self.roblox(g, member.id)).add_field(
                name="By", value=interaction.user.mention)
            if not lift:
                e.set_footer(text="Can't post in #trades · trades don't count · any trader rank removed · "
                                  "lift: Apps › Trade ban again")
            e.timestamp = discord.utils.utcnow()
            await ch.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
        log.info("trades2: %s %s %s", interaction.user, "lifted the trade ban on" if lift else "trade banned", member)
        await interaction.response.send_message(f"{'Lifted' if lift else 'Trade banned'}. {told}", ephemeral=True)

    # --- edits rename the thread -------------------------------------------------------------
    def on_post_edited(self, g: discord.Guild, msg_id: int):
        p = self.st["posts"].get(str(msg_id))
        if not enabled() or not p or p["status"] != "open":
            return
        old = self.renames.pop(str(msg_id), None)
        if old:
            old.cancel()
        self.renames[str(msg_id)] = asyncio.create_task(self.rename_later(g, p))

    async def rename_later(self, g: discord.Guild, p: dict):
        try:
            await asyncio.sleep(RENAME_WAIT)
            ch = g.get_channel(p["channel"])
            msg = await ch.fetch_message(p["msg"])
            m = msg.author
            name = thread_name(msg.content, getattr(m, "display_name", m.name))
            if name != p["name"] and p["status"] == "open":
                th = g.get_thread(p["thread"]) or await self.bot.fetch_channel(p["thread"])
                await th.edit(name=name)
                p["name"] = name
                save(self.st)
                log.info("trades2: renamed thread to %s", name)
        except asyncio.CancelledError:
            pass
        except discord.HTTPException as e:
            log.warning("trades2: couldn't rename after an edit: %s", e)
        finally:
            self.renames.pop(str(p["msg"]), None)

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
        ch = await stafflog.target(self.bot, g, "trades")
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
        await self.expire_trades(g)
        for p in due(self.st, discord.utils.utcnow().timestamp()):
            was = p["status"]
            p["status"] = "expired" if was == "open" else "cleared"
            save(self.st)
            try:
                await self.delete_post(g, p)
                await self.close_thread(g, p, name=None if was == "done" else ("⌛ " + p["name"])[:100])
            except discord.HTTPException:
                log.warning("trades2: couldn't clear %s", p["msg"])
