"""Trades (2026-11-28, Shane): a clean, button-only trading board for BLS bikes and quads. No commands.

Members press "Post a trade" in #💱・trades (they can't type there) and fill in a form: Selling / Buying / Swapping,
the bikes/quads they have and want (one per line, up to 10 each) and notes. The bot checks for obvious mistakes and
shows a private preview (Post it / Fix it) before the card goes up. On a card: 🤝 I'm interested opens a private
thread for the two of them; the poster has ✏️ Edit, ✅ Trade done and ❌ Cancel; 🛡️ Staff (Higher Ups and above)
can Remove (reason DMed) or Edit, logged in #🔒・trade-log. Verified only, 3 open listings each, listings expire
after 7 days (a DM with 🔁 Bump the day before; bumping reposts the card at the bottom).
State: trades.json (gitignored). Buttons carry their own ids ("tr:<action>:<number>"), so they survive restarts.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
from pathlib import Path

import discord

from suggestions import STAFF_FLOOR

FILE = Path(__file__).resolve().parent / "trades.json"
LOG = "trade-log"
MAX_OPEN, EXPIRE_DAYS, MAX_ITEMS, MAX_LINE = 3, 7, 10, 60
DAY = 86400
KINDS = {"sell": "💰 Selling", "buy": "🛒 Buying", "swap": "🔄 Swapping"}
STATUS = {"open": ("Open", 0xFF286E), "done": ("✅ Traded", 0x30A46C), "cancelled": ("❌ Cancelled", 0x5C5F66),
          "removed": ("🛡️ Removed by staff", 0x5C5F66), "expired": ("⌛ Expired", 0x5C5F66)}
PANEL_TEXT = ("## 💱 Trade bikes & quads\n"
              "1. Press **Post a trade**: say what you're selling, buying or swapping, one bike/quad per line.\n"
              "2. Check the preview, then post it.\n"
              "3. Someone likes it? They press **🤝 I'm interested** and you both get a private thread to sort it out.\n"
              "4. Done? Press **✅ Trade done**. Sold some of it? Press **✏️ Edit**.\n"
              f"-# Verified members · {MAX_OPEN} listings each · listings last {EXPIRE_DAYS} days (you get a DM to bump "
              "it) · trade at your own risk and report scams to staff.")
log = logging.getLogger("inspect-bot.trades")


def public_name() -> str:  # read when used: bot.py loads .env after importing this module
    return os.environ.get("TRADES_CHANNEL", "trades")


# --- state and rules ------------------------------------------------------------
def load() -> dict:
    return json.loads(FILE.read_text()) if FILE.exists() else {"next": 1, "items": {}}


def save(st: dict):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    tmp.replace(FILE)


def items(text: str) -> list[str]:
    """One bike/quad per line; bullets and blank lines dropped, repeats dropped (first spelling kept)."""
    out, seen = [], set()
    for line in (text or "").splitlines():
        s = re.sub(r"\s+", " ", line.strip().lstrip("-•*·>").strip())
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def check(kind: str, has: list[str], wants: list[str]) -> str | None:
    """None if the listing makes sense, else what to fix (shown only to the poster)."""
    if kind in ("sell", "swap") and not has:
        return "Add at least one bike/quad you **have**."
    if kind == "buy" and not wants:
        return "Add at least one bike/quad you **want**."
    for label, lst in (("have", has), ("want", wants)):
        if len(lst) > MAX_ITEMS:
            return f"Up to {MAX_ITEMS} bikes/quads in each list ({len(lst)} in what you {label})."
        long = next((x for x in lst if len(x) > MAX_LINE), None)
        if long:
            return f"Keep each line short, one bike/quad per line (\"{long[:30]}…\" is too long)."
    both = {x.lower() for x in has} & {x.lower() for x in wants}
    if both:
        return f"**{next(iter(both))}** is in both lists."
    return None


def open_count(st: dict, uid: int) -> int:
    return sum(1 for t in st["items"].values() if t["by"] == uid and t["status"] == "open")


def can_post(st: dict, member, staff: bool) -> str | None:
    if not any(r.name == "Verified" for r in member.roles):
        return "Verify first (in ✅・verification), then you can post trades."
    if not staff and open_count(st, member.id) >= MAX_OPEN:
        return f"You've got {MAX_OPEN} open listings. Finish, edit or cancel one first."
    return None


def due(st: dict, now: float) -> tuple[list[dict], list[dict]]:
    """(listings to warn about with a Bump DM, listings that have run out)."""
    warn, gone = [], []
    for t in st["items"].values():
        if t["status"] != "open":
            continue
        age = now - t["since"]
        if age >= EXPIRE_DAYS * DAY:
            gone.append(t)
        elif age >= (EXPIRE_DAYS - 1) * DAY and not t.get("warned"):
            warn.append(t)
    return warn, gone


# --- display -----------------------------------------------------------------------
def card(t: dict, guild: discord.Guild | None) -> discord.Embed:
    label, colour = STATUS[t["status"]]
    who = guild.get_member(t["by"]) if guild else None
    name = who.display_name if who else t.get("name", "someone who left")
    e = discord.Embed(colour=colour, title=f"{KINDS[t['kind']]} · {name}")
    if t["has"]:
        e.add_field(name="🏍️ Has", value="\n".join(f"• {x}" for x in t["has"]), inline=True)
    if t["kind"] != "sell" or t["wants"]:
        e.add_field(name="🎯 Wants", value="\n".join(f"• {x}" for x in t["wants"]) or "• Open to offers", inline=True)
    if t.get("notes"):
        e.add_field(name="📝 Notes", value=t["notes"][:300], inline=False)
    if t["status"] == "open":
        e.set_footer(text=f"Trade #{t['n']} · ends")
        e.timestamp = dt.datetime.fromtimestamp(t["since"] + EXPIRE_DAYS * DAY, dt.timezone.utc)
    else:
        e.set_footer(text=f"Trade #{t['n']} · {label}" + (f": {t['reason']}" if t.get("reason") else ""))
    return e


def btn(label, cid, style=discord.ButtonStyle.secondary, emoji=None, disabled=False, row=None):
    return discord.ui.Button(label=label, custom_id=cid, style=style, emoji=emoji, disabled=disabled, row=row)


def view(*buttons) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    for b in buttons:
        v.add_item(b)
    return v


def card_view(t: dict) -> discord.ui.View | None:
    if t["status"] != "open":
        return None
    n = t["n"]
    return view(btn("I'm interested", f"tr:int:{n}", discord.ButtonStyle.primary, "🤝"),
                btn("Edit", f"tr:edit:{n}", emoji="✏️"), btn("Trade done", f"tr:done:{n}", emoji="✅"),
                btn("Cancel", f"tr:cancel:{n}", emoji="❌"), btn("Staff", f"tr:staff:{n}", emoji="🛡️", row=1))


def panel_view() -> discord.ui.View:
    return view(btn("Post a trade", "tr:new:0", discord.ButtonStyle.primary, "💱"))


# --- forms ---------------------------------------------------------------------------
class TradeForm(discord.ui.Modal):
    """New listing, Fix it (prefilled draft), or an edit of listing n (by the poster or staff)."""

    def __init__(self, box: "Trades", draft: dict | None = None, n: int = 0, staff: bool = False):
        super().__init__(title="Edit trade" if n else "Post a trade", timeout=900)
        self.box, self.n, self.staff = box, n, staff
        d = draft or {}
        self.kind = discord.ui.Select(options=[
            discord.SelectOption(label=v.split(" ", 1)[1], value=k, emoji=v.split(" ", 1)[0], default=d.get("kind") == k)
            for k, v in KINDS.items()], placeholder="Pick one")
        self.has = discord.ui.TextInput(label="Bikes/quads you have (one per line)", style=discord.TextStyle.paragraph,
                                        required=False, max_length=700, default="\n".join(d.get("has", [])) or None,
                                        placeholder="Leave empty if you're only buying")
        self.wants = discord.ui.TextInput(label="Bikes/quads you want (one per line)", style=discord.TextStyle.paragraph,
                                          required=False, max_length=700, default="\n".join(d.get("wants", [])) or None,
                                          placeholder="Leave empty for open to offers")
        self.notes = discord.ui.TextInput(label="Notes (optional)", required=False, max_length=300,
                                          default=d.get("notes") or None, placeholder="Colour, upgrades, when you're on")
        self.add_item(discord.ui.Label(text="What kind of trade?", component=self.kind))
        for x in (self.has, self.wants, self.notes):
            self.add_item(x)

    async def on_submit(self, interaction: discord.Interaction):
        draft = {"kind": self.kind.values[0], "has": items(self.has.value), "wants": items(self.wants.value),
                 "notes": self.notes.value.strip()}
        await self.box.submitted(interaction, draft, self.n, self.staff)


class RemoveForm(discord.ui.Modal, title="Remove listing"):
    def __init__(self, box: "Trades", n: int):
        super().__init__(timeout=900)
        self.box, self.n = box, n
        self.why = discord.ui.TextInput(label="Reason (sent to them)", max_length=200,
                                        placeholder="e.g. Not a BLS bike / Duplicate listing / Scam report")
        self.add_item(self.why)

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.staff_remove(interaction, self.n, self.why.value.strip())


# --- the feature -------------------------------------------------------------------
class Trades:
    def __init__(self, bot: discord.Client):
        self.bot = bot
        self.st = load()
        self.drafts: dict[int, dict] = {}  # previews waiting for Post it, by member id (lost on restart: fine)

    def channel(self, g: discord.Guild, suffix: str):
        return next((c for c in g.text_channels if c.name.endswith("・" + suffix) or c.name == suffix), None)

    def is_staff(self, member) -> bool:
        floor = discord.utils.get(member.guild.roles, name=STAFF_FLOOR)
        return member.guild_permissions.administrator or bool(floor and member.top_role >= floor)

    def guild(self) -> discord.Guild | None:
        return self.bot.guild() if hasattr(self.bot, "guild") else None

    async def handle(self, interaction: discord.Interaction) -> bool:
        """Called for every interaction; True if it was one of ours."""
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("tr:"):
            return False
        _, action, n = cid.split(":")
        n = int(n)
        try:
            await self.route(interaction, action, n)
        except Exception:
            log.exception("trades: %s failed", cid)
            if not interaction.response.is_done():
                await interaction.response.send_message("Something went wrong. Try again in a minute.", ephemeral=True)
        return True

    async def route(self, interaction, action, n):
        say = lambda text: interaction.response.send_message(text, ephemeral=True)  # noqa: E731
        if action == "bump":  # from a DM: no guild on the interaction
            return await self.bump(interaction, n)
        member = interaction.user
        staff = isinstance(member, discord.Member) and self.is_staff(member)
        if action == "new":
            why_not = can_post(self.st, member, staff)
            return await (say(why_not) if why_not else interaction.response.send_modal(TradeForm(self)))
        if action in ("post", "fix"):
            draft = self.drafts.get(member.id)
            if not draft:
                return await say("That preview has run out. Press **Post a trade** again.")
            if action == "fix":
                return await interaction.response.send_modal(TradeForm(self, draft))
            return await self.post(interaction, draft)
        t = self.st["items"].get(str(n))
        if not t:
            return await say("I can't find that listing any more.")
        if action == "sremove" or action == "sedit":
            if not staff:
                return await say("Only Higher Ups and above can do that.")
            if t["status"] != "open":
                return await say("That listing is already closed.")
            return await interaction.response.send_modal(
                RemoveForm(self, n) if action == "sremove" else TradeForm(self, t, n, staff=True))
        if action == "staff":
            if not staff:
                return await say("Only Higher Ups and above can use the staff button.")
            return await interaction.response.send_message(
                f"🛡️ Trade #{n}: what do you want to do?", ephemeral=True,
                view=view(btn("Remove", f"tr:sremove:{n}", discord.ButtonStyle.danger, "🗑️"),
                          btn("Edit", f"tr:sedit:{n}", emoji="✏️")))
        if t["status"] != "open":
            return await say("That listing is closed.")
        if action == "int":
            return await self.interested(interaction, t)
        if member.id != t["by"]:
            return await say("This isn't your listing.")
        if action == "edit":
            return await interaction.response.send_modal(TradeForm(self, t, n))
        if action in ("done", "cancel"):
            return await self.close(interaction, t, "done" if action == "done" else "cancelled")

    # --- posting ---
    async def submitted(self, interaction, draft, n, staff_edit):
        problem = check(draft["kind"], draft["has"], draft["wants"])
        if problem:
            self.drafts[interaction.user.id] = draft
            return await interaction.response.send_message(
                f"⚠️ {problem}", ephemeral=True, view=view(btn("Fix it", "tr:fix:0", discord.ButtonStyle.primary, "✏️")))
        if n:  # an edit goes straight onto the card
            return await self.apply_edit(interaction, n, draft, staff_edit)
        self.drafts[interaction.user.id] = draft
        preview = dict(draft, n=self.st["next"], by=interaction.user.id, name=interaction.user.display_name,
                       status="open", since=discord.utils.utcnow().timestamp())
        await interaction.response.send_message(
            "**Preview** (only you can see this). Look right?", embed=card(preview, interaction.guild), ephemeral=True,
            view=view(btn("Post it", "tr:post:0", discord.ButtonStyle.success, "✅"), btn("Fix it", "tr:fix:0", emoji="✏️")))

    async def post(self, interaction, draft):
        g, member = interaction.guild, interaction.user
        why_not = can_post(self.st, member, self.is_staff(member))
        if why_not:
            return await interaction.response.edit_message(content=why_not, embed=None, view=None)
        ch = self.channel(g, public_name())
        n = self.st["next"]
        t = dict(draft, n=n, by=member.id, name=member.display_name, status="open",
                 since=discord.utils.utcnow().timestamp(), threads={})
        msg = await ch.send(embed=card(t, g), view=card_view(t))
        t["msg"] = msg.id
        self.st["items"][str(n)] = t
        self.st["next"] = n + 1
        save(self.st)
        self.drafts.pop(member.id, None)
        await interaction.response.edit_message(content=f"✅ Posted: {msg.jump_url}", embed=None, view=None)

    async def apply_edit(self, interaction, n, draft, staff_edit):
        t = self.st["items"][str(n)]
        t.update(draft)
        save(self.st)
        await self.refresh(interaction.guild, t)
        await interaction.response.send_message(f"✏️ Trade #{n} updated.", ephemeral=True)
        if staff_edit and interaction.user.id != t["by"]:
            await self.log(interaction.guild, f"✏️ **{interaction.user.display_name}** edited trade #{n}", t)
            await self.dm(interaction.guild, t, f"✏️ Staff edited your trade listing #{n} in "
                                                f"{interaction.guild.name}. Have a look: {self.link(interaction.guild, t)}")

    # --- trading ---
    async def interested(self, interaction, t):
        g, member = interaction.guild, interaction.user
        if member.id == t["by"]:
            return await interaction.response.send_message("That's your own listing.", ephemeral=True)
        if not any(r.name == "Verified" for r in member.roles):
            return await interaction.response.send_message("Verify first, then you can trade.", ephemeral=True)
        ch = self.channel(g, public_name())
        old = g.get_thread(t.get("threads", {}).get(str(member.id), 0))
        if old and not old.archived:
            return await interaction.response.send_message(f"You've already got a thread for this: {old.mention}",
                                                           ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        poster = g.get_member(t["by"])
        th = await ch.create_thread(name=f"Trade #{t['n']} · {member.display_name}"[:90],
                                    type=discord.ChannelType.private_thread, invitable=False,
                                    reason=f"trade #{t['n']}")
        await th.add_user(member)
        if poster:
            await th.add_user(poster)
        await th.send(f"🤝 {poster.mention if poster else t.get('name')}, {member.mention} is interested in your trade "
                      f"#{t['n']}. Sort it out here, then meet up in BLS.\n-# Only you two (and staff) can see this. "
                      "When it's done, the poster presses ✅ Trade done on the listing.",
                      embed=card(t, g), allowed_mentions=discord.AllowedMentions(users=True))
        t.setdefault("threads", {})[str(member.id)] = th.id
        save(self.st)
        await interaction.followup.send(f"Thread opened: {th.mention}", ephemeral=True)

    async def close(self, interaction, t, status):
        t["status"] = status
        save(self.st)
        await interaction.response.edit_message(embed=card(t, interaction.guild), view=None)
        await self.archive_threads(interaction.guild, t)

    async def archive_threads(self, g, t):
        for tid in t.get("threads", {}).values():
            th = g.get_thread(tid)
            if th and not th.archived:
                try:
                    await th.send("🔒 This listing is closed, so this thread is closing too.")
                    await th.edit(archived=True)
                except discord.HTTPException:
                    pass

    # --- staff ---
    async def staff_remove(self, interaction, n, why):
        t = self.st["items"][str(n)]
        t["status"], t["reason"] = "removed", why
        save(self.st)
        g = interaction.guild
        await self.refresh(g, t)
        await self.archive_threads(g, t)
        await interaction.response.send_message(f"🗑️ Trade #{n} removed.", ephemeral=True)
        await self.log(g, f"🗑️ **{interaction.user.display_name}** removed trade #{n}: {why}", t)
        await self.dm(g, t, f"🛡️ Staff removed your trade listing #{n} in {g.name}.\n**Reason:** {why}\n"
                            "-# Questions? Message a Higher Up.")

    # --- upkeep ---
    async def bump(self, interaction, n):
        t = self.st["items"].get(str(n))
        g = self.guild()
        if not t or not g or interaction.user.id != t["by"] or t["status"] != "open":
            return await interaction.response.send_message("That listing can't be bumped any more.", ephemeral=True)
        ch = self.channel(g, public_name())
        try:
            old = await ch.fetch_message(t["msg"])
            await old.delete()
        except discord.HTTPException:
            pass
        t["since"], t["warned"] = discord.utils.utcnow().timestamp(), False
        msg = await ch.send(embed=card(t, g), view=card_view(t))
        t["msg"] = msg.id
        save(self.st)
        await interaction.response.edit_message(content=f"🔁 Bumped for another {EXPIRE_DAYS} days: {msg.jump_url}",
                                                view=None)

    async def tick(self, g):
        warn, gone = due(self.st, discord.utils.utcnow().timestamp())
        for t in warn:
            t["warned"] = True
            await self.dm(g, t, f"⌛ Your trade listing #{t['n']} in {g.name} ends tomorrow. Still trading?",
                          view(btn("Bump it", f"tr:bump:{t['n']}", discord.ButtonStyle.primary, "🔁")))
        for t in gone:
            t["status"] = "expired"
            await self.refresh(g, t)
            await self.archive_threads(g, t)
        if warn or gone:
            save(self.st)

    async def refresh(self, g, t):
        ch = self.channel(g, public_name())
        try:
            msg = await ch.fetch_message(t["msg"])
            await msg.edit(embed=card(t, g), view=card_view(t))
        except (discord.HTTPException, AttributeError, KeyError):
            log.warning("trades: couldn't refresh #%s", t["n"])

    def link(self, g, t) -> str:
        ch = self.channel(g, public_name())
        return f"https://discord.com/channels/{g.id}/{ch.id if ch else 0}/{t.get('msg', 0)}"

    async def dm(self, g, t, text, v=None):
        who = g.get_member(t["by"])
        if who:
            try:
                await who.send(text, view=v or discord.utils.MISSING)
            except discord.HTTPException:
                pass

    async def log(self, g, text, t):
        ch = self.channel(g, LOG)
        if ch:
            await ch.send(text, embed=card(t, g), allowed_mentions=discord.AllowedMentions.none())

    async def ensure_panel(self, g):
        """Post the panel in the trades channel once (and again if it was deleted)."""
        ch = self.channel(g, public_name())
        if not ch:
            return
        key = f"panel:{ch.id}"
        if self.st.get(key):
            try:
                await ch.fetch_message(self.st[key])
                return
            except discord.NotFound:
                pass
        msg = await ch.send(PANEL_TEXT, view=panel_view())
        self.st[key] = msg.id
        save(self.st)
