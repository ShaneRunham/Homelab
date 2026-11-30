"""/giveaway (2026-11-30, Shane): giveaways run by DPGS HQ itself, to replace Dyno (16 giveaways Sep-Nov 2026, mostly
1-2 hours long). Same staff as /announce (Higher Ups and above, plus +).

/giveaway [ping] [channel] → form (prize, how long, winners, details) → ephemeral preview (Post it / Edit / Cancel) →
a house card in #🎉・giveaways pinging @🎉 Giveaways, with a 🎉 Enter button (press again to leave). Verified members
only. When time's up (checked every 30 s) the bot picks the winners at random from entrants still in the server, greys
the card and posts "Congratulations" pinging them. Staff: message menu › Apps › "Manage giveaway" → End now / Reroll
one winner / Cancel. State: giveaways.json (gitignored). Buttons carry their ids ("gw:<action>:<n>").
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import random
import re
from pathlib import Path

import discord

from announce import parse_when
from cards import GREY, house

FILE = Path(__file__).resolve().parent / "giveaways.json"
CHANNEL, ROLE = "giveaways", "Giveaways"
COLOUR = 0xFF5C8A
MAX_DAYS = 14
log = logging.getLogger("inspect-bot.giveaway")


# --- rules ------------------------------------------------------------------------------
def parse_length(text: str, now: dt.datetime) -> int | None:
    """End time as a unix timestamp from "30m", "2h", "1h30m", "1d", "2 days" or a time like "fri 9pm" (UK).
    None if it can't tell, it's in the past, or it's over 14 days away."""
    t = text.strip().lower()
    parts = re.findall(r"(\d+)\s*(d|day|days|h|hr|hrs|hour|hours|m|min|mins|minute|minutes)\b", t)
    if parts and re.fullmatch(r"(\s*\d+\s*[a-z]+\s*)+", t):
        secs = sum(int(n) * {"d": 86400, "h": 3600, "m": 60}[u[0]] for n, u in parts)
        end = int(now.timestamp()) + secs
    else:
        end = parse_when(text, now)
    if not end or end <= now.timestamp() + 30 or end > now.timestamp() + MAX_DAYS * 86400:
        return None
    return end


def pick(entries: list[int], k: int, still_here, exclude=()) -> list[int]:
    pool = [u for u in dict.fromkeys(entries) if still_here(u) and u not in exclude]
    return random.sample(pool, min(k, len(pool)))


def card(gw: dict) -> discord.Embed:
    n = len(gw["entries"])
    if gw.get("cancelled"):
        return house(GREY, "🎉 GIVEAWAY · CANCELLED", gw["prize"], gw.get("details") or None,
                     [("Hosted by", f"<@{gw['host']}>", True)])
    fields = [("Ends" if not gw.get("ended") else "Ended", f"<t:{gw['ends']}:F>\n<t:{gw['ends']}:R>", True),
              ("Winners", str(gw["winners"]), True), ("Hosted by", f"<@{gw['host']}>", True),
              ("Entries", str(n), True)]
    if gw.get("ended"):
        won = gw.get("won", [])
        fields.append(("🏆 Won by", ", ".join(f"<@{u}>" for u in won) if won else "Nobody entered", False))
        return house(GREY, "🎉 GIVEAWAY · ENDED", gw["prize"], gw.get("details") or None, fields)
    return house(COLOUR, "🎉 GIVEAWAY", gw["prize"],
                 ((gw.get("details") or "") + "\n\n" if gw.get("details") else "") + "Press **🎉 Enter** to join. "
                 "Press it again to leave.", fields,
                 footer="DPGS · Verified members only · winners picked at random")


def view(gw: dict) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    done = bool(gw.get("ended") or gw.get("cancelled"))
    v.add_item(discord.ui.Button(label="Enter" if not done else "Closed", emoji="🎉", style=discord.ButtonStyle.success,
                                 custom_id=f"gw:enter:{gw['n']}", disabled=done))
    return v


def buttons(*items) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    for label, emoji, cid, style in items:
        v.add_item(discord.ui.Button(label=label, emoji=emoji, custom_id=cid, style=style))
    return v


# --- form -------------------------------------------------------------------------------
class GiveawayForm(discord.ui.Modal):
    def __init__(self, box: "Giveaways", d: dict):
        super().__init__(title="🎉 Giveaway", timeout=1800)
        self.box, self.d = box, d
        self.prize = discord.ui.TextInput(label="Prize", max_length=100, default=d.get("prize"),
                                          placeholder="e.g. Purple BLS KTM")
        self.length = discord.ui.TextInput(label="How long", max_length=40, default=d.get("length") or "2h",
                                           placeholder="e.g. 30m · 2h · 1d · fri 9pm (UK time)")
        self.count = discord.ui.TextInput(label="Winners", max_length=2, default=str(d.get("winners", 1)))
        self.details = discord.ui.TextInput(label="Details (optional)", style=discord.TextStyle.paragraph,
                                            max_length=500, required=False, default=d.get("details"),
                                            placeholder="e.g. Must be in the crew a week · DM the host to claim")
        for x in (self.prize, self.length, self.count, self.details):
            self.add_item(x)

    async def on_submit(self, interaction: discord.Interaction):
        self.d.update(prize=self.prize.value.strip(), length=self.length.value.strip(),
                      details=self.details.value.strip())
        self.d["winners"] = min(max(int(self.count.value) if self.count.value.strip().isdigit() else 1, 1), 20)
        self.box.drafts[interaction.user.id] = self.d  # kept so Edit can bring it back
        end = parse_length(self.d["length"], discord.utils.utcnow())
        if not end:
            return await interaction.response.send_message(
                f"I can't tell when **{self.d['length']}** ends. Try `30m`, `2h`, `1d` or `fri 9pm` "
                f"(up to {MAX_DAYS} days).", ephemeral=True, view=buttons(("Edit", "✏️", f"gw:edit:{interaction.user.id}",
                                                                           discord.ButtonStyle.secondary)))
        self.d["ends"] = end
        # a length ("2h") counts from Post it, not from the form; a set time ("fri 9pm") stays put
        self.d["secs"] = end - int(discord.utils.utcnow().timestamp()) if not parse_when(self.d["length"],
                                                                                         discord.utils.utcnow()) else None
        self.box.drafts[interaction.user.id] = self.d
        await self.box.preview(interaction)


# --- the feature ---------------------------------------------------------------------------
class Giveaways:
    def __init__(self, bot, allowed):
        self.bot, self.allowed, self.drafts = bot, allowed, {}
        self.st = json.loads(FILE.read_text()) if FILE.exists() else {"next": 1, "items": {}}

    def save(self):
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, indent=1, ensure_ascii=False))
        tmp.replace(FILE)

    @staticmethod
    def role(g):
        return next((r for r in g.roles if r.name == ROLE or r.name.endswith(" " + ROLE)), None)

    @staticmethod
    def channel(g, d):
        if d.get("channel"):
            return g.get_channel(d["channel"])
        return next((c for c in g.text_channels if c.name.split("・")[-1] == CHANNEL), None)

    def problem(self, g, ch) -> str | None:
        if not ch:
            return "No giveaways channel found."
        p = ch.permissions_for(g.me)
        if not (p.view_channel and p.send_messages and p.embed_links):
            return f"I can't post in {ch.mention} yet (I need View, Send Messages and Embed Links there)."
        return None

    async def start(self, interaction: discord.Interaction, ping: bool, channel):
        if not self.allowed(interaction.user):
            return await interaction.response.send_message("Only staff can run giveaways.", ephemeral=True)
        d = {"ping": ping, "channel": channel.id if channel else None, "winners": 1}
        await interaction.response.send_modal(GiveawayForm(self, d))

    def draft_card(self, d, host) -> dict:
        return {"n": "preview", "prize": d["prize"], "details": d["details"], "ends": d["ends"],
                "winners": d["winners"], "host": host, "entries": []}

    async def preview(self, interaction: discord.Interaction):
        g, d = interaction.guild, self.drafts[interaction.user.id]
        ch, role = self.channel(g, d), self.role(g) if d["ping"] else None
        note = [f"-# 👀 Preview, only you can see this. Posts in {ch.mention if ch else '(no channel)'}"
                + (f" and pings {role.mention}." if role else ", no ping.")]
        if problem := self.problem(g, ch):
            note.append(f"-# ⚠️ {problem}")
        uid = interaction.user.id
        kw = dict(content="\n".join(note), embed=card(self.draft_card(d, uid)),
                  view=buttons(("Post it", "🎉", f"gw:post:{uid}", discord.ButtonStyle.success),
                               ("Edit", "✏️", f"gw:edit:{uid}", discord.ButtonStyle.secondary),
                               ("Cancel", None, f"gw:drop:{uid}", discord.ButtonStyle.secondary)))
        if interaction.type == discord.InteractionType.component:
            await interaction.response.edit_message(**kw)
        else:
            await interaction.response.send_message(**kw, ephemeral=True)

    async def post(self, interaction: discord.Interaction):
        g, d = interaction.guild, self.drafts[interaction.user.id]
        ch = self.channel(g, d)
        if problem := self.problem(g, ch):
            return await interaction.response.send_message(problem, ephemeral=True)
        if d.get("secs"):
            d["ends"] = int(discord.utils.utcnow().timestamp()) + d["secs"]
        if d["ends"] <= discord.utils.utcnow().timestamp() + 30:
            return await interaction.response.send_message("That end time has passed. Press Edit and set a new one.",
                                                           ephemeral=True)
        await interaction.response.defer()
        n = self.st["next"]
        gw = dict(self.draft_card(d, interaction.user.id), n=n, channel=ch.id)
        role = self.role(g) if d["ping"] else None
        msg = await ch.send(role.mention if role else None, embed=card(gw), view=view(gw),
                            allowed_mentions=discord.AllowedMentions(roles=[role] if role else False))
        gw["msg"] = msg.id
        self.st["items"][str(n)], self.st["next"] = gw, n + 1
        self.save()
        self.drafts.pop(interaction.user.id, None)
        log.info("giveaway #%s started by %s: %s", n, interaction.user, gw["prize"])
        await interaction.edit_original_response(content=f"Giveaway posted 🎉 {msg.jump_url}", embed=None, view=None)

    # --- buttons and menus -----------------------------------------------------------
    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("gw:"):
            return False
        _, action, arg = cid.split(":")
        try:
            if action == "enter":
                await self.enter(interaction, arg)
            elif action in ("end", "reroll", "cancel"):
                await self.manage(interaction, action, arg)
            elif int(arg) != interaction.user.id or (action != "edit" and interaction.user.id not in self.drafts):
                await interaction.response.send_message("That preview has expired. Run /giveaway again.",
                                                        ephemeral=True)
            elif action == "edit":
                await interaction.response.send_modal(GiveawayForm(self, self.drafts.get(interaction.user.id)
                                                                   or {"ping": True, "winners": 1}))
            elif action == "drop":
                self.drafts.pop(interaction.user.id, None)
                await interaction.response.edit_message(content="Cancelled, nothing was posted.", embed=None, view=None)
            elif action == "post":
                await self.post(interaction)
        except Exception:
            log.exception("giveaway: %s failed", cid)
            if not interaction.response.is_done():
                await interaction.response.send_message("Something went wrong. Try again in a minute.", ephemeral=True)
        return True

    async def enter(self, interaction, key):
        gw = self.st["items"].get(key)
        m = interaction.user
        if not gw or gw.get("ended") or gw.get("cancelled"):
            return await interaction.response.send_message("This giveaway has closed.", ephemeral=True)
        if not any(r.name == "Verified" for r in m.roles):
            return await interaction.response.send_message("Verify first in ✅・verification, then you can enter.",
                                                           ephemeral=True)
        if m.id in gw["entries"]:
            gw["entries"].remove(m.id)
            said = "You've left the giveaway."
        else:
            gw["entries"].append(m.id)
            said = f"You're in for **{gw['prize']}**. Good luck! 🍀"
        self.save()
        await interaction.response.edit_message(embed=card(gw), view=view(gw))
        await interaction.followup.send(said, ephemeral=True)

    async def open_manage(self, interaction: discord.Interaction, message: discord.Message):
        """Message menu › Apps › Manage giveaway."""
        if not self.allowed(interaction.user):
            return await interaction.response.send_message("Only staff can manage giveaways.", ephemeral=True)
        gw = next((x for x in self.st["items"].values() if x.get("msg") == message.id), None)
        if not gw:
            return await interaction.response.send_message("That isn't a DPGS HQ giveaway.", ephemeral=True)
        k, live = str(gw["n"]), not (gw.get("ended") or gw.get("cancelled"))
        items = [("End now", "⏹️", f"gw:end:{k}", discord.ButtonStyle.primary),
                 ("Cancel it", "🗑️", f"gw:cancel:{k}", discord.ButtonStyle.danger)] if live else \
                [("Reroll one winner", "🎲", f"gw:reroll:{k}", discord.ButtonStyle.primary)] if gw.get("ended") else []
        if not items:
            return await interaction.response.send_message("This giveaway was cancelled.", ephemeral=True)
        await interaction.response.send_message(f"**{gw['prize']}** · {len(gw['entries'])} entries", view=buttons(*items),
                                                ephemeral=True)

    async def manage(self, interaction, action, key):
        gw = self.st["items"].get(key)
        if not self.allowed(interaction.user) or not gw:
            return await interaction.response.send_message("Can't do that.", ephemeral=True)
        await interaction.response.edit_message(content="Done ✅", view=None)
        if action == "end" and not gw.get("ended"):
            await self.finish(interaction.guild, gw)
        elif action == "cancel" and not gw.get("ended"):
            gw["cancelled"] = True
            self.save()
            await self.redraw(interaction.guild, gw)
        elif action == "reroll" and gw.get("ended"):
            new = pick(gw["entries"], 1, lambda u: interaction.guild.get_member(u), exclude=gw.get("won", []))
            ch = interaction.guild.get_channel(gw["channel"])
            if not new:
                return await interaction.followup.send("Nobody else entered, so there's no one to reroll to.",
                                                       ephemeral=True)
            gw.setdefault("won", []).append(new[0])
            self.save()
            await self.redraw(interaction.guild, gw)
            await ch.send(f"🎲 Reroll: congratulations <@{new[0]}>, you won **{gw['prize']}**! "
                          f"Message <@{gw['host']}> to claim it.",
                          reference=ch.get_partial_message(gw["msg"]),
                          allowed_mentions=discord.AllowedMentions(users=[discord.Object(new[0])]))

    async def redraw(self, g, gw):
        ch = g.get_channel(gw["channel"])
        try:
            await ch.get_partial_message(gw["msg"]).edit(embed=card(gw), view=view(gw))
        except discord.HTTPException as e:
            log.warning("giveaway #%s: couldn't update the card: %s", gw["n"], e)

    async def finish(self, g, gw):
        gw["won"] = pick(gw["entries"], gw["winners"], lambda u: g.get_member(u))
        gw["ended"] = True
        self.save()
        await self.redraw(g, gw)
        ch = g.get_channel(gw["channel"])
        if gw["won"]:
            who = ", ".join(f"<@{u}>" for u in gw["won"])
            text = f"🎉 Congratulations {who}, you won **{gw['prize']}**! Message <@{gw['host']}> to claim it."
        else:
            text = f"Nobody entered the **{gw['prize']}** giveaway, so there's no winner."
        try:
            await ch.send(text, reference=ch.get_partial_message(gw["msg"]),
                          allowed_mentions=discord.AllowedMentions(users=[discord.Object(u) for u in gw["won"]]))
        except discord.HTTPException as e:
            log.warning("giveaway #%s: couldn't announce the winner: %s", gw["n"], e)
        log.info("giveaway #%s ended: %s", gw["n"], gw["won"])

    async def tick(self, g):
        now = discord.utils.utcnow().timestamp()
        for gw in list(self.st["items"].values()):
            if not gw.get("ended") and not gw.get("cancelled") and gw["ends"] <= now:
                await self.finish(g, gw)
