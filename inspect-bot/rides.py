"""Who's riding? + ride recaps (2026-12-01, Shane; rides-plan.md).

Who's riding: a pinned card in #🏍️・rideouts with 🏍️ Start a ride (and /ride). The caller says where (optional) and
when (now / 15 / 30 / 60 min); the bot pings @Rideouts with I'm in / Can't. At RIDE_AT riders it flips to "Ride's on",
pings the riders and links 🏍️・Rideout VC. Unfilled calls expire EXPIRE_H hours after the start time. One call per
member per hour; the caller or staff can cancel.
Recap: while a ride is on (a quick ride that filled, or an /announce rideout event that started) the bot notes who is in
Rideout VC. When the VC has been empty for EMPTY_MIN minutes (or the event ends) it replies under the ride post with who
rode, how long, and a nudge to post clips in #📸・media. Each rider's ride count goes up (shown on /rider).
State: rides.json (gitignored). Buttons: "rd:<action>:<n>".
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import discord

import cards
from suggestions import STAFF_FLOOR

FILE = Path(__file__).resolve().parent / "rides.json"
CHANNEL, VC, ROLE = "rideouts", "Rideout VC", "Rideouts"
RIDE_AT, EXPIRE_H, COOLDOWN, EMPTY_MIN, MAX_H = 3, 2, 3600, 10, 6
WHEN = {"now": 0, "15": 15, "30": 30, "60": 60}
GREEN, AMBER = 0x30A46C, 0xF5A524
log = logging.getLogger("inspect-bot.rides")


def load() -> dict:
    st = json.loads(FILE.read_text()) if FILE.exists() else {}
    for k, v in (("next", 1), ("rides", {}), ("last_call", {}), ("count", {}), ("sessions", {})):
        st.setdefault(k, v)
    return st


def when_label(r: dict) -> str:
    return "now" if r["start"] - r["made"] < 60 else f"<t:{int(r['start'])}:t> (<t:{int(r['start'])}:R>)"


def duration(secs: float) -> str:
    m = int(secs // 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def names(g, ids) -> str:
    return ", ".join(getattr(g.get_member(u), "display_name", "someone") for u in ids) or "nobody yet"


def call_embed(g, r: dict) -> discord.Embed:
    who = getattr(g.get_member(r["by"]), "display_name", "Someone")
    where = f"📍 {r['where']}\n\n" if r.get("where") else ""
    if r["status"] == "on":
        return cards.house(GREEN, "🏍️ RIDE'S ON", f"{who}'s ride · {when_label(r)}",
                           f"{where}**Riding ({len(r['in'])}):** {names(g, r['in'])}\n\n👉 Jump in {cards.ch(g, VC)}")
    if r["status"] in ("expired", "cancelled"):
        return cards.house(cards.GREY, "🏍️ RIDE CALL", f"{who}'s ride · {'didn’t fill' if r['status'] == 'expired' else 'cancelled'}",
                           f"{where}**In:** {names(g, r['in'])}")
    need = max(0, RIDE_AT - len(r["in"]))
    return cards.house(cards.PURPLE, "🏍️ RIDE CALL", f"{who} wants to ride · {when_label(r)}",
                       f"{where}**In ({len(r['in'])}/{RIDE_AT}):** {names(g, r['in'])}\n"
                       f"-# Needs {need} more · expires <t:{int(r['start'] + EXPIRE_H * 3600)}:R>")


def call_view(r: dict) -> discord.ui.View | None:
    if r["status"] not in ("open", "on"):
        return None
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label=f"I'm in · {len(r['in'])}", emoji="✅", style=discord.ButtonStyle.success,
                                 custom_id=f"rd:in:{r['n']}"))
    v.add_item(discord.ui.Button(label="Can't", emoji="✖️", custom_id=f"rd:cant:{r['n']}"))
    if r["status"] == "open":
        v.add_item(discord.ui.Button(label="Cancel", style=discord.ButtonStyle.danger, custom_id=f"rd:cancel:{r['n']}"))
    return v


def card(g) -> discord.Embed:
    return cards.house(cards.PURPLE, "🏍️ WHO'S RIDING?", "Fancy a ride? Get one going",
                       cards.steps(["**Tap Start a ride.** Say where, and now or later",
                                    "**@Rideouts gets pinged.** People tap **I'm in**",
                                    f"**{RIDE_AT} riders and it's on.** Jump in {cards.ch(g, VC)}"]),
                       [("Good to know", f"One ride call per person an hour · it expires after {EXPIRE_H} hours if "
                                         "nobody's in · after the ride you get a recap", False)])


def card_view() -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Start a ride", emoji="🏍️", style=discord.ButtonStyle.primary, custom_id="rd:start:0"))
    return v


class RideForm(discord.ui.Modal, title="Start a ride"):
    def __init__(self, box: "Rides"):
        super().__init__(timeout=600)
        self.box = box
        self.where = discord.ui.TextInput(label="Where? (optional)", required=False, max_length=80,
                                          placeholder="e.g. BLS Chicago, meet at the docks")
        self.add_item(self.where)
        self.when = discord.ui.Select(options=[discord.SelectOption(label="Now", value="now", default=True),
                                               discord.SelectOption(label="In 15 minutes", value="15"),
                                               discord.SelectOption(label="In 30 minutes", value="30"),
                                               discord.SelectOption(label="In 1 hour", value="60")])
        self.add_item(discord.ui.Label(text="When?", component=self.when))

    async def on_submit(self, interaction: discord.Interaction):
        await self.box.post_call(interaction, self.where.value.strip(), (self.when.values or ["now"])[0])


class Rides:
    def __init__(self, bot):
        self.bot = bot
        self.st = load()

    def save(self):
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, indent=1))
        tmp.replace(FILE)

    def channel(self, g):
        return next((c for c in g.text_channels if c.name.split("・")[-1] == CHANNEL), None)

    def vc(self, g):
        return next((c for c in g.voice_channels if c.name.split("・")[-1] == VC), None)

    def role(self, g):
        return next((r for r in g.roles if r.name == ROLE or r.name.endswith(" " + ROLE)), None)

    def is_staff(self, m) -> bool:
        floor = discord.utils.get(m.guild.roles, name=STAFF_FLOOR)
        return m.guild_permissions.administrator or bool(floor and m.top_role >= floor)

    def rides_of(self, uid: int) -> int:
        return self.st["count"].get(str(uid), 0)

    # --- ride calls -------------------------------------------------------------------------------
    async def start(self, interaction: discord.Interaction):
        m = interaction.user
        if not any(r.name == "Verified" for r in m.roles):
            return await interaction.response.send_message("Verify first, then you can call a ride.", ephemeral=True)
        wait = COOLDOWN - (time.time() - self.st["last_call"].get(str(m.id), 0))
        if wait > 0:
            return await interaction.response.send_message(
                f"You called a ride recently. You can call another <t:{int(time.time() + wait)}:R>.", ephemeral=True)
        await interaction.response.send_modal(RideForm(self))

    async def post_call(self, interaction: discord.Interaction, where: str, when: str):
        g, m, ch = interaction.guild, interaction.user, self.channel(interaction.guild)
        if not ch:
            return await interaction.response.send_message("Can't find the rideouts channel.", ephemeral=True)
        now = time.time()
        r = {"n": self.st["next"], "by": m.id, "where": where, "made": now, "start": now + WHEN[when] * 60,
             "in": [m.id], "cant": [], "status": "open", "channel": ch.id}
        self.st["next"] += 1
        role = self.role(g)
        msg = await ch.send(f"[{role.mention}]" if role else None, embed=call_embed(g, r), view=call_view(r),
                            allowed_mentions=discord.AllowedMentions(roles=[role] if role else False))
        r["msg"] = msg.id
        self.st["rides"][str(r["n"])] = r
        self.st["last_call"][str(m.id)] = now
        self.save()
        log.info("rides: %s called ride %s", m, r["n"])
        await interaction.response.send_message(f"🏍️ Ride call posted: {msg.jump_url}", ephemeral=True)

    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("rd:"):
            return False
        _, action, n = cid.split(":")
        try:
            if action == "start":
                return await self.start(interaction) or True
            r = self.st["rides"].get(n)
            if not r or r["status"] not in ("open", "on"):
                await interaction.response.send_message("That ride's over.", ephemeral=True)
                return True
            g, uid = interaction.guild, interaction.user.id
            if action == "cancel":
                if uid != r["by"] and not self.is_staff(interaction.user):
                    return await interaction.response.send_message("Only the person who called it (or staff) can.",
                                                                    ephemeral=True) or True
                r["status"] = "cancelled"
            elif action == "in":
                if uid in r["in"]:
                    if uid == r["by"]:
                        return await interaction.response.send_message("It's your ride, you're in.", ephemeral=True) or True
                    r["in"].remove(uid)
                else:
                    r["in"].append(uid)
                    if uid in r["cant"]:
                        r["cant"].remove(uid)
            elif action == "cant":
                if uid in r["in"] and uid != r["by"]:
                    r["in"].remove(uid)
                if uid not in r["cant"]:
                    r["cant"].append(uid)
            went_on = r["status"] == "open" and len(r["in"]) >= RIDE_AT
            if went_on:
                r["status"] = "on"
                self.begin_session(f"ride:{r['n']}", r["channel"], r["msg"], max(time.time(), r["start"]),
                                   f"{getattr(g.get_member(r['by']), 'display_name', 'Someone')}'s ride")
            self.save()
            await interaction.response.edit_message(embed=call_embed(g, r), view=call_view(r))
            if went_on:
                await interaction.channel.send(
                    f"🏍️ **Ride's on!** {' '.join(f'<@{u}>' for u in r['in'])} jump in {cards.ch(g, VC)}",
                    reference=interaction.message, allowed_mentions=discord.AllowedMentions(users=True))
        except Exception:
            log.exception("rides: %s failed", cid)
            if not interaction.response.is_done():
                await interaction.response.send_message("Something went wrong. Try again in a minute.", ephemeral=True)
        return True

    # --- recaps ------------------------------------------------------------------------------------
    def begin_session(self, key, channel_id, msg_id, start, title):
        if key not in self.st["sessions"]:
            self.st["sessions"][key] = {"channel": channel_id, "msg": msg_id, "start": start, "title": title,
                                        "seen": [], "last_busy": None, "began": None}

    def on_event_update(self, after, announce_st: dict):
        """An /announce rideout event went live: start a session replying under its post."""
        if after.status != discord.EventStatus.active:
            return
        post = next(((mid, e) for mid, e in announce_st.get("events", {}).items() if e["event"] == after.id), None)
        if post:
            self.begin_session(f"event:{after.id}", post[1]["channel"], int(post[0]), time.time(), after.name)
            self.save()

    async def tick(self, g: discord.Guild):
        now = time.time()
        for r in self.st["rides"].values():
            if r["status"] == "open" and now > r["start"] + EXPIRE_H * 3600:
                r["status"] = "expired"
                try:
                    await g.get_channel(r["channel"]).get_partial_message(r["msg"]).edit(embed=call_embed(g, r), view=None)
                except (discord.HTTPException, AttributeError):
                    pass
                self.save()
        vc = self.vc(g)
        here = [m.id for m in (vc.members if vc else []) if not m.bot]
        for key, s in list(self.st["sessions"].items()):
            if now < s["start"]:
                continue
            if here:
                s["began"] = s["began"] or now
                s["last_busy"] = now
                s["seen"] = sorted(set(s["seen"]) | set(here))
            idle = now - (s["last_busy"] or s["start"])
            if idle >= EMPTY_MIN * 60 or now - s["start"] > MAX_H * 3600:
                del self.st["sessions"][key]
                if len(s["seen"]) >= 2:
                    await self.recap(g, s)
            self.save()

    async def recap(self, g, s):
        for u in s["seen"]:
            self.st["count"][str(u)] = self.st["count"].get(str(u), 0) + 1
        ch = g.get_channel(s["channel"])
        if not ch:
            return
        e = cards.house(AMBER, "🏁 RIDE RECAP", f"{s['title']} · {duration((s['last_busy'] or s['start']) - (s['began'] or s['start']))}",
                        f"**Rode ({len(s['seen'])}):** {names(g, s['seen'])}\n\n📸 Got clips? Drop them in {cards.ch(g, 'media')}")
        try:
            ref = ch.get_partial_message(s["msg"]).to_reference(fail_if_not_exists=False)
            await ch.send(embed=e, reference=ref, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as ex:
            log.warning("rides: recap failed: %s", ex)
        log.info("rides: recap for %s, %s riders", s["title"], len(s["seen"]))
