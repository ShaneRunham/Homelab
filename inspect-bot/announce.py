"""/announce (2026-12-01, Shane): staff announcements in the DPGS house styles. Looks chosen 2026-11-30
(mock-up https://claude.ai/artifact/QV8k8qFYwWLsnQcmkF7A5C):

  A  Post: a plain message like BLS staff post ("# 🏍️ Title", [@Role], "- " bullets, "## 🔗 Resources:"), sent through a
     webhook with the staff member's own name and picture.
  B  Post + DPGS emoji: the same, with the 3D logo in the heading and DPGS number tiles on the top-level bullets.
  C  Card: an embed with a colour strip per type and the logo in the corner, sent by the bot. Rideouts get RSVP buttons.

/announce type:<…> [ping] [channel] opens a form, then shows an ephemeral preview (real role pills and channel links)
with Post it / Edit / Cancel. Nothing is posted until Post it. Polls are native Discord polls (post style only).
Staff = Higher Ups and above, plus the + role. While .env ANNOUNCE_USERS is set (comma-separated ids), only those people can use it.
Buttons carry their own ids ("an:<action>:<…>"); drafts live in memory, RSVPs in announce.json (gitignored).

Rideout events (2026-11-30, Shane): when a rideout's When reads as a real time, Post it also makes a Discord server
event in 🏍️・Rideout VC (DPGS banner as cover). The post links the event instead of RSVP buttons / the ✅ reaction, so
members press Interested and Discord reminds them. The bot starts the event at its time and ends it EVENT_HOURS later
(it also ends by itself once the VC empties). Message menu › Apps › Cancel rideout cancels the event and marks the post.
No readable time, no VC, or a failed create: the post goes out the old way. Events are kept in announce.json["events"].
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import discord

from suggestions import STAFF_FLOOR

FILE = Path(__file__).resolve().parent / "announce.json"
EMOJI = json.loads((Path(__file__).resolve().parent / "assets/brand/emoji/ids.json").read_text())
LOGO_URL = "https://cdn.discordapp.com/emojis/" + EMOJI["dpgs"].rstrip(">").split(":")[-1] + ".png?size=256"
UK = ZoneInfo("Europe/London")
FOOTER = "DPGS Staff · Earn your spot"
ALSO_ALLOWED = ("+",)  # roles below Higher Ups that may still announce (Shane, 2026-11-30)
STYLES = {"a": "Post", "b": "Post + DPGS emoji", "card": "Card"}
TYPES = {  # key -> what it looks like, who it pings and where it goes by default (channel name ending)
    "news": dict(name="📢 News", label="📢 CREW NEWS", emoji="📢", colour=0xFF286E, role="Announcements",
                 channel="announcements", style="b"),
    "rideout": dict(name="🏍️ Rideout", label="🏍️ RIDEOUT", emoji="🏍️", colour=0x9664FF, role="Rideouts",
                    channel="rideouts", style="b"),
    "battle": dict(name="⚔️ Battle", label="⚔️ BATTLE", emoji="⚔️", colour=0xE5484D, role="Battles",
                   channel="battles", style="card"),
    "poll": dict(name="🗳️ Poll", label="🗳️ POLL", emoji="🗳️", colour=0xFFAF28, role="Polls",
                 channel="announcements", style="b"),
    "giveaway": dict(name="🎉 Giveaway", label="🎉 GIVEAWAY", emoji="🎉", colour=0xFF5C8A, role="Giveaways",
                     channel="giveaways", style="b"),
    "trades": dict(name="💱 Trades", label="💱 TRADES", emoji="💱", colour=0x30A46C, role="Trades",
                   channel="trades-chat", style="card"),
    "alert": dict(name="⚠️ Heads up", label="⚠️ HEADS UP", emoji="⚠️", colour=0xF5A524, role="Announcements",
                  channel="announcements", style="card"),
}
EVENTS = ("rideout", "battle")  # forms with When / Where, and a Host line
SERVER_EVENTS = ("rideout",)  # types that also get a Discord server event
EVENT_VC, EVENT_HOURS = "Rideout VC", 3
BANNER = Path(__file__).resolve().parent / "assets/brand/bot_banner.png"  # 1500x600 = the event cover's 2.5:1
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
log = logging.getLogger("inspect-bot.announce")


# --- text ---------------------------------------------------------------------------
def parse_when(text: str, now: dt.datetime) -> int | None:
    """UK time from what staff type ("fri 9pm", "tomorrow 21:00", "4 dec 20:30", "4/12 21:00", "21:00") as a unix
    timestamp, or None when it can't tell (the text is then shown as written)."""
    t = text.strip().lower().replace(",", " ").replace(" at ", " ")
    m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?\s*$", t)
    if not m or (not m[2] and not m[3]):
        return None
    hour, minute = int(m[1]), int(m[2] or 0)
    if m[3]:
        hour = hour % 12 + (12 if m[3] == "pm" else 0)
    if hour > 23 or minute > 59:
        return None
    day, now = t[:m.start()].strip(), now.astimezone(UK)
    date = now.date()
    if day in ("", "today", "tonight"):
        pass
    elif day == "tomorrow":
        date += dt.timedelta(days=1)
    elif day[:3] in DAYS and day.isalpha():
        date += dt.timedelta(days=(DAYS.index(day[:3]) - date.weekday()) % 7)
    elif d := re.fullmatch(r"(\d{1,2})\s*(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*", day) or \
            re.fullmatch(r"(\d{1,2})/(\d{1,2})", day):
        month = MONTHS.index(d[2]) + 1 if d[2].isalpha() and d[2] in MONTHS else (int(d[2]) if d[2].isdigit() else 0)
        try:
            date = dt.date(date.year, month, int(d[1]))
        except ValueError:
            return None
        if date < now.date():
            date = date.replace(year=date.year + 1)
    else:
        return None
    when = dt.datetime.combine(date, dt.time(hour, minute), UK)
    if when < now and day in ("", "today", "tonight") or (when < now and day[:3] in DAYS):
        when += dt.timedelta(days=7 if day[:3] in DAYS else 1)  # "21:00" after 21:00 means tomorrow
    return int(when.timestamp())


def when_text(text: str, now: dt.datetime) -> str:
    ts = parse_when(text, now)
    return f"<t:{ts}:F> (<t:{ts}:R>)" if ts else text


def event_link(gid: int, eid: int) -> str:
    return f"https://discord.com/events/{gid}/{eid}"


def event_time(d: dict, now: dt.datetime) -> int | None:
    """When the server event starts, or None when this post gets no event (wrong type, unreadable or past time)."""
    if d["type"] not in SERVER_EVENTS:
        return None
    ts = parse_when(d.get("when", ""), now)
    return ts if ts and ts > now.timestamp() + 60 else None


def event_desc(d: dict, host_name: str) -> str:
    """Plain text: event descriptions don't show custom emoji or mentions."""
    body = re.sub(r"<a?:(\w+):\d+>", "", d.get("body", "")).strip()
    return ((body + "\n\n" if body else "") + f"📍 {d['where']}\n🧑‍✈️ Host: {host_name}")[:900]


def cancelled_text(content: str) -> str:
    """A cancelled rideout post: a notice under the heading, the event link line gone."""
    lines = [l for l in content.split("\n") if "discord.com/events/" not in l and not l.startswith("📅")]
    return "\n".join(lines[:1] + ["### ❌ This rideout is cancelled."] + lines[1:]).strip()


def emojify(text: str) -> str:
    """:dpgs_1: typed in the form becomes the real server emoji (webhooks and embeds need the full form)."""
    return re.sub(r"(?<!<):(dpgs\w*):(?!\d)", lambda m: EMOJI.get(m[1], m[0]), text)


def number_bullets(text: str) -> str:
    """Style B: top-level "- " bullets get DPGS number tiles (1-9); sub-bullets stay as they are."""
    n, out = 0, []
    for line in text.split("\n"):
        if line.startswith("- ") and n < 9:
            n += 1
            line = f"- {EMOJI[f'dpgs_{n}']} " + line[2:]
        out.append(line)
    return "\n".join(out)


def bullets(text: str) -> str:
    return "\n".join(l if l.lstrip().startswith("-") else f"- {l}" for l in text.strip().split("\n") if l.strip())


def post_text(d: dict, role, host, now, event: str | None = None) -> str:
    """Styles A and B: the message as BLS staff write theirs."""
    T, b = TYPES[d["type"]], d["style"] == "b"
    title = "Poll" if d["type"] == "poll" else d["title"]  # a poll's question is already in the poll box
    lines = [f"# {EMOJI['dpgs'] if b else T['emoji']} {title}"]
    if d.get("everyone"):
        lines.append("[@everyone]")
    elif role:
        lines.append(f"[{role.mention}]")
    body = d.get("body", "").strip()
    if d["type"] in EVENTS:
        ev = [f"- 🕘 **When:** {when_text(d['when'], now)}", f"- 📍 **Where:** {d['where']}"]
        if host:
            ev.append(f"- 🧑‍✈️ **Host:** {host.mention}")
        if b:
            ev = [re.sub(r"^- \S+ ", f"- {EMOJI[f'dpgs_{i}']} ", l) for i, l in enumerate(ev, 1)]
        body = (body + "\n\n" if body else "") + "\n".join(ev)
        body += (f"\n\n📅 **Coming?** Tap **Interested** on the event so you get a reminder:\n{event}" if event else
                 f"\n\nReact {EMOJI['dpgs_yes'] if b else '✅'} if you're coming!")
    elif b:
        body = number_bullets(body)
    if body:
        lines += ["", emojify(body)]
    if d.get("links", "").strip():
        lines += ["", f"## {EMOJI['dpgs_new'] if b else '🔗'} Resources:", emojify(bullets(d["links"]))]
    return "\n".join(lines)


def card_embed(d: dict, host, now) -> discord.Embed:
    """Style C."""
    T = TYPES[d["type"]]
    e = discord.Embed(colour=T["colour"], title=d["title"], description=emojify(d.get("body", "").strip()) or None,
                      timestamp=now)
    e.set_author(name=T["label"])
    if d["type"] in EVENTS:
        e.add_field(name="When", value=when_text(d["when"], now), inline=True)
        e.add_field(name="Where", value=d["where"][:1000], inline=True)
        if host:
            e.add_field(name="Host", value=host.mention, inline=True)
    if d.get("links", "").strip():
        e.add_field(name="Links", value=emojify(bullets(d["links"]))[:1000], inline=False)
    e.set_thumbnail(url=LOGO_URL)
    e.set_footer(text=FOOTER, icon_url=LOGO_URL)
    return e


def poll_of(d: dict) -> discord.Poll:
    p = discord.Poll(question=d["title"][:300], duration=dt.timedelta(hours=d["hours"]))
    for a in d["answers"]:
        p.add_answer(text=a[:55])
    return p


def rsvp_view(going: int = 0, maybe: int = 0) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label=f"I'm in · {going}", emoji="✅", style=discord.ButtonStyle.success,
                                 custom_id="an:rsvp:in"))
    v.add_item(discord.ui.Button(label=f"Maybe · {maybe}", emoji="🤔", custom_id="an:rsvp:maybe"))
    return v


def event_view(url: str) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Coming? Tap Interested on the event", emoji="📅", url=url))
    return v


def preview_view(uid: int) -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(label="Post it", emoji="📢", style=discord.ButtonStyle.success, custom_id=f"an:post:{uid}"))
    v.add_item(discord.ui.Button(label="Edit", emoji="✏️", custom_id=f"an:edit:{uid}"))
    v.add_item(discord.ui.Button(label="Cancel", custom_id=f"an:cancel:{uid}", style=discord.ButtonStyle.secondary))
    return v


# --- form ------------------------------------------------------------------------------
class AnnounceForm(discord.ui.Modal):
    def __init__(self, box: "Announce", d: dict):
        T = TYPES[d["type"]]
        super().__init__(title=f"{T['name']} announcement"[:45], timeout=1800)
        self.box, self.d, self.inputs = box, d, {}
        poll, event = d["type"] == "poll", d["type"] in EVENTS
        self.field("title", "Question" if poll else "Title", max_length=300 if poll else 100,
                   placeholder="e.g. Where should Friday's rideout go?" if poll else
                   "e.g. Friday rideout" if event else "e.g. Trades v2 is live!")
        if poll:
            self.field("answers", "Answers (one per line, 2 to 10)", style=discord.TextStyle.paragraph, max_length=600,
                       placeholder="Chicago docks\nSan Andreas hills\nMiami beach")
            self.field("hours", "How long it stays open (hours)", max_length=3, default="24")
        if event:
            self.field("when", "When (UK time)", max_length=60, placeholder="e.g. fri 9pm · tomorrow 21:00 · 4 dec 20:30")
            self.field("where", "Where", max_length=100, placeholder="e.g. BLS Chicago, meet at the docks")
        self.field("body", "Note (optional)" if poll else "Details (optional)" if event else "Message",
                   style=discord.TextStyle.paragraph, max_length=1500, required=not (poll or event),
                   placeholder="Like a normal message. - for bullets, **bold**, :dpgs_1: for DPGS emoji")
        if not event and not poll:
            self.field("links", "Links (optional, one per line)", style=discord.TextStyle.paragraph, max_length=400,
                       required=False, placeholder=f"How trading works: #💱・trades")
        if not poll:
            self.style = discord.ui.Select(options=[discord.SelectOption(label=v, value=k, default=k == d["style"])
                                                    for k, v in STYLES.items()])
            self.add_item(discord.ui.Label(text="Style", component=self.style))

    def field(self, key, label, **kw):
        kw.setdefault("default", self.d.get(key) if key != "answers" else "\n".join(self.d.get("answers", [])) or None)
        if kw["default"] is not None:
            kw["default"] = str(kw["default"])
        self.inputs[key] = discord.ui.TextInput(label=label, **kw)
        self.add_item(self.inputs[key])

    async def on_submit(self, interaction: discord.Interaction):
        for k, box in self.inputs.items():
            self.d[k] = box.value.strip()
        if self.d["type"] == "poll":
            self.d["answers"] = [a.strip() for a in self.d["answers"].split("\n") if a.strip()][:10]
            if len(self.d["answers"]) < 2:
                return await interaction.response.send_message("A poll needs at least 2 answers.", ephemeral=True)
            self.d["hours"] = min(max(int(self.d["hours"]) if self.d["hours"].isdigit() else 24, 1), 768)
        else:
            self.d["style"] = self.style.values[0] if self.style.values else self.d["style"]
        self.box.drafts[interaction.user.id] = self.d
        await self.box.preview(interaction)


# --- the feature -----------------------------------------------------------------------
class Announce:
    def __init__(self, bot):
        self.bot, self.drafts = bot, {}
        self.st = json.loads(FILE.read_text()) if FILE.exists() else {"rsvp": {}}

    def save(self):
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, indent=1))
        tmp.replace(FILE)

    def allowed(self, member) -> bool:
        only = {int(x) for x in os.environ.get("ANNOUNCE_USERS", "").split(",") if x.strip().isdigit()}
        if only:
            return member.id in only
        floor = discord.utils.get(member.guild.roles, name=STAFF_FLOOR)
        return (member.guild_permissions.administrator or bool(floor and member.top_role >= floor)
                or any(r.name in ALSO_ALLOWED for r in member.roles))

    @staticmethod
    def role(g: discord.Guild, d: dict):
        if not d["ping"]:
            return None
        want = TYPES[d["type"]]["role"]
        return next((r for r in g.roles if r.name == want or r.name.endswith(" " + want)), None)

    @staticmethod
    def channel(g: discord.Guild, d: dict):
        if d.get("channel"):
            return g.get_channel(d["channel"])
        return next((c for c in g.text_channels if c.name.endswith(TYPES[d["type"]]["channel"])), None)

    async def start(self, interaction: discord.Interaction, kind: str, ping: bool, channel, everyone: bool = False):
        if not self.allowed(interaction.user):
            return await interaction.response.send_message("Only staff can make announcements.", ephemeral=True)
        if everyone and not interaction.user.guild_permissions.mention_everyone:
            return await interaction.response.send_message("You can't ping @everyone in this server.", ephemeral=True)
        d = {"type": kind, "style": TYPES[kind]["style"], "ping": ping and not everyone, "everyone": everyone,
             "channel": channel.id if channel else None}
        await interaction.response.send_modal(AnnounceForm(self, d))

    def render(self, g, d, member, event: str | None = None) -> dict:
        """What gets sent: kwargs for send(), the same for the preview and the real post. event = the server
        event's link, which replaces the RSVP buttons / reaction."""
        now, role = discord.utils.utcnow(), self.role(g, d)
        host = member if d["type"] in EVENTS else None
        if d["type"] == "poll":
            text = post_text(d, role, None, now)
            return {"content": text, "poll": poll_of(d)}
        if d["style"] == "card":
            out = {"content": "@everyone" if d.get("everyone") else role.mention if role else None,
                   "embed": card_embed(d, host, now)}
            if event:
                out["view"] = event_view(event)
            elif d["type"] == "rideout":
                out["view"] = rsvp_view()
            return out
        return {"content": post_text(d, role, host, now, event)}

    async def preview(self, interaction: discord.Interaction):
        d, g = self.drafts[interaction.user.id], interaction.guild
        ch, out = self.channel(g, d), self.render(g, d, interaction.user)
        how = ("as a card from the bot" if d["style"] == "card" and d["type"] != "poll"
               else "as you (your name and picture)")
        note = [f"-# 👀 Preview, only you can see this. Posts in {ch.mention if ch else '(no channel found)'} {how}."]
        if out.pop("poll", None):
            note.append("-# The poll goes under it: " + " · ".join(d["answers"]) + f" ({d['hours']} h).")
        if d.get("everyone"):
            note.append("-# 📣 This pings **@everyone**.")
        elif not self.role(g, d) and d["ping"]:
            note.append(f"-# ⚠️ No **{TYPES[d['type']]['role']}** role found, so it won't ping anyone.")
        if d["type"] in SERVER_EVENTS:
            note.append(self.event_note(g, d))
        problem = self.problem(g, d, ch, out)
        if problem:
            note.append(f"-# ⚠️ {problem}")
        content = ((out.get("content") or "") + "\n\n" + "\n".join(note)).strip()
        out.pop("view", None)
        kw = dict(content=content[:2000], embed=out.get("embed"), view=preview_view(interaction.user.id),
                  ephemeral=True)
        if interaction.response.is_done():
            await interaction.followup.send(**kw)
        elif interaction.type == discord.InteractionType.component:
            kw.pop("ephemeral")
            await interaction.response.edit_message(**kw)
        else:
            await interaction.response.send_message(**kw)

    @staticmethod
    def vc(g: discord.Guild):
        return next((c for c in g.voice_channels if c.name.endswith(EVENT_VC)), None)

    def event_note(self, g, d) -> str:
        vc = self.vc(g)
        if not event_time(d, discord.utils.utcnow()):
            return "-# ⚠️ I can't read that time (or it's past), so no server event. It'll use RSVP instead."
        if not vc or not g.me.guild_permissions.create_events:
            return "-# ⚠️ No Rideout VC or no Create Events permission, so no server event. It'll use RSVP instead."
        return (f"-# 📅 A server event in {vc.mention} is made too. The post links to it instead of RSVP, "
                "and Discord reminds everyone who taps Interested.")

    async def make_event(self, g, d, member):
        """The rideout's server event, or None (the post then falls back to RSVP)."""
        ts, vc = event_time(d, discord.utils.utcnow()), self.vc(g)
        if not ts or not vc or not g.me.guild_permissions.create_events:
            return None
        try:
            return await g.create_scheduled_event(
                name=d["title"][:100], start_time=dt.datetime.fromtimestamp(ts, dt.timezone.utc),
                entity_type=discord.EntityType.voice, channel=vc, privacy_level=discord.PrivacyLevel.guild_only,
                description=event_desc(d, member.display_name), image=BANNER.read_bytes(),
                reason=f"/announce rideout by {member}")
        except discord.HTTPException as e:
            log.warning("announce: couldn't make the rideout event: %s", e)
            return None

    def problem(self, g, d, ch, out) -> str | None:
        if not ch:
            return "No channel to post in."
        if len(out.get("content") or "") > 2000:
            return f"Too long for one message ({len(out['content'])} of 2000 characters). Cut it down with Edit."
        p = ch.permissions_for(g.me)
        if d["style"] == "card" and d["type"] != "poll":
            if not (p.view_channel and p.send_messages and p.embed_links):
                return f"I can't post cards in {ch.mention} (I need View, Send and Embed Links there)."
        elif not p.manage_webhooks:
            return f"I can't post as you in {ch.mention} (I need Manage Webhooks there)."
        return None

    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("an:"):
            return False
        _, action, arg = cid.split(":")
        try:
            if action == "rsvp":
                await self.rsvp(interaction, arg)
            elif action == "evcancel":
                await self.cancel_event(interaction, arg)
            elif int(arg) != interaction.user.id or interaction.user.id not in self.drafts:
                await interaction.response.send_message("That preview has expired. Run /announce again.",
                                                        ephemeral=True)
            elif action == "edit":
                await interaction.response.send_modal(AnnounceForm(self, self.drafts[interaction.user.id]))
            elif action == "cancel":
                self.drafts.pop(interaction.user.id, None)
                await interaction.response.edit_message(content="Cancelled, nothing was posted.", embed=None, view=None)
            elif action == "post":
                await self.post(interaction)
        except Exception:
            log.exception("announce: %s failed", cid)
            if not interaction.response.is_done():
                await interaction.response.send_message("Something went wrong. Try again in a minute.", ephemeral=True)
        return True

    async def post(self, interaction: discord.Interaction):
        g, member = interaction.guild, interaction.user
        d = self.drafts[member.id]
        ch, out = self.channel(g, d), self.render(g, d, member)
        problem = self.problem(g, d, ch, out)
        if problem:
            return await interaction.response.send_message(problem, ephemeral=True)
        await interaction.response.defer()
        role = self.role(g, d)
        mentions = discord.AllowedMentions(everyone=bool(d.get("everyone")), users=False, roles=[role] if role else False)
        ev = await self.make_event(g, d, member) if d["type"] in SERVER_EVENTS else None
        if ev:
            out = self.render(g, d, member, event_link(g.id, ev.id))
        try:
            if d["style"] == "card" and d["type"] != "poll":
                msg = await ch.send(**out, allowed_mentions=mentions)
            else:
                hook = await self.hook(ch)
                msg = await hook.send(**out, username=member.display_name[:80], avatar_url=member.display_avatar.url,
                                      allowed_mentions=mentions, wait=True)
        except Exception:
            if ev:
                await ev.delete()  # no post, no event
            raise
        if ev:
            self.st.setdefault("events", {})[str(msg.id)] = {"event": ev.id, "channel": ch.id, "style": d["style"],
                                                            "start": int(ev.start_time.timestamp())}
            self.save()
            try:
                await ev.edit(description=(ev.description or "") + f"\n\n📣 {msg.jump_url}")
            except discord.HTTPException as e:
                log.warning("announce: couldn't link the post in the event: %s", e)
        elif d["style"] != "card" and d["type"] in EVENTS:
            try:
                await ch.get_partial_message(msg.id).add_reaction(
                    discord.PartialEmoji.from_str(EMOJI["dpgs_yes"]) if d["style"] == "b" else "✅")
            except discord.HTTPException as e:
                log.warning("announce: couldn't add the RSVP reaction: %s", e)
        self.drafts.pop(member.id, None)
        log.info("announce: %s posted a %s (%s) in #%s%s", member, d["type"], d["style"], ch.name,
                 f" with event {ev.id}" if ev else "")
        await interaction.edit_original_response(content=f"Posted ✅ {msg.jump_url}", embed=None, view=None)

    async def hook(self, ch: discord.TextChannel) -> discord.Webhook:
        """One webhook per channel, made by the bot, reused for every staff member."""
        for w in await ch.webhooks():
            if w.user and w.user.id == self.bot.user.id and w.name == "DPGS Announce":
                return w
        return await ch.create_webhook(name="DPGS Announce", reason="/announce posts as the staff member")

    async def rsvp(self, interaction: discord.Interaction, choice: str):
        key = str(interaction.message.id)
        r = self.st["rsvp"].setdefault(key, {"in": [], "maybe": []})
        uid, other = interaction.user.id, "maybe" if choice == "in" else "in"
        if uid in r[choice]:
            r[choice].remove(uid)
            said = "Took your name off."
        else:
            r[choice].append(uid)
            if uid in r[other]:
                r[other].remove(uid)
            said = "You're in. 🏍️" if choice == "in" else "Marked as maybe."
        self.save()
        await interaction.response.edit_message(view=rsvp_view(len(r["in"]), len(r["maybe"])))
        await interaction.followup.send(said, ephemeral=True)

    # --- rideout events: start, end, cancel ---------------------------------------------------------------------
    async def tick(self, g: discord.Guild):
        """Every minute: start events at their time, end them EVENT_HOURS later, forget them after that.
        An entry is dropped before the bot ends or cancels its event, so event_gone doesn't mark the post."""
        now = discord.utils.utcnow().timestamp()
        for mid, e in list(self.st.get("events", {}).items()):
            due_end = now >= e["start"] + EVENT_HOURS * 3600
            if now < e["start"] or (e.get("started") and not due_end):
                continue
            if due_end:
                self.st["events"].pop(mid)
            else:
                e["started"] = True
            self.save()
            try:
                ev = await g.fetch_scheduled_event(e["event"])
                if ev.status == discord.EventStatus.scheduled:
                    await (ev.cancel(reason="Never started") if due_end else ev.start(reason="Rideout time"))
                elif ev.status == discord.EventStatus.active and due_end:
                    await ev.end(reason=f"Rideout over ({EVENT_HOURS} h)")
            except discord.NotFound:
                self.st["events"].pop(mid, None)  # deleted by hand
                self.save()
            except discord.HTTPException as ex:
                log.warning("announce: rideout event %s: %s", e["event"], ex)

    async def open_cancel(self, interaction: discord.Interaction, message: discord.Message):
        """Message menu › Apps › Cancel rideout: asks first, the button does it."""
        if not self.allowed(interaction.user):
            return await interaction.response.send_message("Only staff can cancel rideouts.", ephemeral=True)
        if str(message.id) not in self.st.get("events", {}):
            return await interaction.response.send_message(
                "That isn't a rideout post with a server event (or it's already over).", ephemeral=True)
        v = discord.ui.View(timeout=300)
        v.add_item(discord.ui.Button(label="Yes, cancel it", emoji="❌", style=discord.ButtonStyle.danger,
                                     custom_id=f"an:evcancel:{message.id}"))
        await interaction.response.send_message(
            "Cancel this rideout? The server event is cancelled (people who tapped Interested drop it) and the post "
            "is marked cancelled. This can't be undone.", view=v, ephemeral=True)

    async def cancel_event(self, interaction: discord.Interaction, mid: str):
        e = self.st.get("events", {}).get(mid)
        if not self.allowed(interaction.user) or not e:
            return await interaction.response.edit_message(content="Nothing to cancel.", view=None)
        await interaction.response.defer()
        g = interaction.guild
        self.st["events"].pop(mid, None)  # first, so event_gone leaves the post to us
        self.save()
        try:
            ev = await g.fetch_scheduled_event(e["event"])
            if ev.status == discord.EventStatus.scheduled:
                await ev.cancel(reason=f"Cancelled by {interaction.user}")
            elif ev.status == discord.EventStatus.active:
                await ev.end(reason=f"Cancelled by {interaction.user}")
        except discord.NotFound:
            pass
        url = await self.mark_cancelled(g, mid, e)
        log.info("announce: %s cancelled the rideout %s", interaction.user, mid)
        await interaction.edit_original_response(content=f"Cancelled ❌ {url or ''}".strip(), view=None)

    async def event_gone(self, g: discord.Guild, event_id: int):
        """A rideout's event was cancelled or deleted in Discord itself (not by the bot): mark its post too."""
        mid = next((k for k, e in self.st.get("events", {}).items() if e["event"] == event_id), None)
        if not mid:
            return
        e = self.st["events"].pop(mid)
        self.save()
        await self.mark_cancelled(g, mid, e)
        log.info("announce: rideout event %s was cancelled in Discord; post %s marked", event_id, mid)

    async def mark_cancelled(self, g: discord.Guild, mid: str, e: dict) -> str | None:
        """Grey card or "❌ This rideout is cancelled." on the post. Its link, or None if the post is gone."""
        ch = g.get_channel(e["channel"])
        try:
            msg = await ch.fetch_message(int(mid))
        except (discord.NotFound, AttributeError):
            return None
        if e["style"] == "card":
            em = msg.embeds[0]
            em.colour = discord.Colour(0x6B6B76)
            em.set_author(name=f"{em.author.name} · CANCELLED")
            em.title = f"❌ {em.title}"
            await msg.edit(embed=em, view=None)
        else:
            hook = await self.hook(ch)
            await hook.edit_message(msg.id, content=cancelled_text(msg.content),
                                    allowed_mentions=discord.AllowedMentions.none())
        return msg.jump_url
