#!/usr/bin/env python3
"""Inspection bot for one Discord server. /inspect (or every Monday 10:00) checks roles, permissions, bots,
channels, safety settings and member activity and posts the report in #bot-testing.
Two things it does besides reporting (2026-11-26):
- Activity: notes when each member last sent a message or joined voice (times only, never message content),
  kept in activity.json, so the report can list members quiet for 2+ weeks.
- Names (self-renames get the handle added back too, 2026-12-01): when Bloxlink renames someone to "RobloxName (@RobloxUser)", it renames them to
  "TheirServerName (@RobloxUser)", using the names remembered in names.json (see nicknames.py).
- Welcome: a Rider Licence card for each join, redrawn VERIFIED when they verify, REVOKED on leave (welcome.py).
- Suggestions: a button-only suggestions channel with a staff queue and voting (suggestions.py, 2026-11-28).
- Trades v2: members type trades in #trades, the bot threads each post, moves stray replies, clears after 7 days;
  staff apps Move to trades-chat / Remove listing (trades2.py, 2026-11-29, TRADES2=on).
- Trades v3: 🤝 per-trade confirms, trader ranks (traderank.py), reports with Uphold/Dismiss, /trades, member menus
  Trade ban (staff) and Trades profile, thread renames after edits (2026-11-30).
- Levels: XP for chat, voice and media clips, /rank card, /leaderboard, level badges, weekly top riders (levels.py,
  2026-11-30, LEVELS=silent|on; replaces Arcane).
- Staff log: #staff-log with a thread per log (stafflog.py); mod log of deletes, edits, nicknames, kicks,
  bans and leaves (modlog.py, 2026-11-30).
- Weekly summary: Sundays 18:55 a DM to Shane with the week's numbers (summary.py, SUMMARY=on).
- Rides: Who's riding? ride calls, ride recaps; garage and /rider profile (rides.py, garage.py, 2026-12-01).
- Spam trap: non-staff posting in #trap are softbanned (messages wiped), logged (trap.py, 2026-11-30, TRAP=on).
- Media: #media is photos/videos/clip links only, each post gets a thread, chat is removed, replies are moved
  into the post's thread (media.py, 2026-11-30, MEDIA=on).
- Activity check: monthly ✅ I'm active card, day-4 DM reminder, report in bot-testing (checkin.py, CHECKINS=on).
- Strikes: rideout rules and a staff strike record, member menu > Apps > Give strike (strikes.py, 2026-11-28).
- Backup: every Sunday 04:00 it saves the whole layout to backups/auto-*.json (snapshot.py), keeping 12.
It changes nothing else: no roles or channels; the only messages it removes are in #trades (trades2.py) and #media
(media.py)."""
import asyncio
import datetime as dt
import json
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

import announce
import checkin
import checks
import giveaway
import nicknames
import selfroles
import snapshot
import strikes
import suggestions
import trades2
import media
import trap
import levels
import modlog
import summary
import rides
import garage
import welcome

load_dotenv()
TOKEN = os.environ["INSPECT_BOT_TOKEN"]
GUILD_ID = int(os.environ.get("GUILD_ID") or 0)
REPORT_CHANNEL = os.environ.get("REPORT_CHANNEL", "bot-testing")
WEEKLY = dt.time(10, 0, tzinfo=ZoneInfo("Europe/London"))
BACKUP_AT = dt.time(4, 0, tzinfo=ZoneInfo("Europe/London"))  # Sundays: snapshot.py layout backup
WEEKLY_ON = os.environ.get("WEEKLY_REPORT", "on") != "off"  # Shane turned it off 2026-11-27; /inspect still works
COLOUR = {checks.RED: 0xE5484D, checks.AMBER: 0xF5A524, checks.GREEN: 0x30A46C, checks.INFO: 0x8B8D98}
NO_PINGS = discord.AllowedMentions.none()
# Decisions already made, so /inspect stops flagging them (comma-separated role names, in .env)
ACCEPT_ADMIN = [n.strip() for n in os.environ.get("ACCEPT_ADMIN_ROLES", "").split(",") if n.strip()]
KEEP_ROLES = [n.strip() for n in os.environ.get("KEEP_EMPTY_ROLES", "").split(",") if n.strip()]
ACTIVITY = Path(__file__).resolve().parent / "activity.json"

log = logging.getLogger("inspect-bot")


class InspectBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = True  # for role member counts and bots; a privileged intent (Developer Portal)
        intents.guild_messages = True  # activity: when someone posts; trades: the post itself
        intents.message_content = True  # trades v2 names threads from posts (privileged, on since 2026-11-29)
        intents.voice_states = True  # activity: when someone joins voice
        intents.guild_scheduled_events = True  # rideout events cancelled in Discord itself (announce.py)
        intents.moderation = True  # mod log: bans and unbans (modlog.py)
        super().__init__(intents=intents, allowed_mentions=NO_PINGS)
        self.tree = app_commands.CommandTree(self)
        data = json.loads(ACTIVITY.read_text()) if ACTIVITY.exists() else {}
        self.since = dt.datetime.fromisoformat(data["since"]) if "since" in data else discord.utils.utcnow()
        self.seen = {int(k): dt.datetime.fromisoformat(v) for k, v in data.get("seen", {}).items()}
        self.dirty = "since" not in data
        self.names = nicknames.load_names()
        self.suggestions = suggestions.Suggestions(self)
        self.strikes = strikes.Strikes(self)
        self.trades = trades2.Trades2(self)
        self.media = media.Media(self)
        self.levels = levels.Levels(self)
        self.modlog = modlog.ModLog(self)
        self.summary = summary.Summary(self)
        self.rides = rides.Rides(self)
        self.garage = garage.Garage(self)
        self.trap = trap.Trap(self, lambda g: next((c for c in g.text_channels if REPORT_CHANNEL in c.name), None))
        self.checkins = checkin.Checkins(self)
        self.announce = announce.Announce(self)
        self.selfroles = selfroles.SelfRoles()
        self.giveaways = giveaway.Giveaways(self, self.announce.allowed)
        self.welcome = welcome.Welcome(os.environ.get("WELCOME_CARDS", "off") == "on")

    def guild(self) -> discord.Guild | None:
        if GUILD_ID:
            return self.get_guild(GUILD_ID)
        return self.guilds[0] if len(self.guilds) == 1 else None

    async def on_ready(self):
        if WEEKLY_ON and not weekly.is_running():
            weekly.start()
        if not save_activity.is_running():
            save_activity.start()
        if not weekly_backup.is_running():
            weekly_backup.start()
        if not suggestion_tick.is_running():
            suggestion_tick.start()
        if not giveaway_tick.is_running():
            giveaway_tick.start()
        if not levels_tick.is_running():
            levels_tick.start()
        await self.set_up()
        await self.show_status()
        g = self.guild()
        if g:
            await self.suggestions.ensure_panel(g)
            await self.trades.catch_up(g)

    async def on_interaction(self, interaction: discord.Interaction):
        for box in (self.suggestions, self.strikes, self.trades, self.checkins, self.announce, self.selfroles,
                    self.giveaways, self.levels, self.rides, self.garage):  # buttons and forms of each feature
            if await box.handle(interaction):
                return  # commands go to the tree

    async def show_status(self):
        """Profile status: "Watching 41 riders 🏍️", updated as people join and leave."""
        g = self.guild()
        if g:
            n = sum(1 for m in g.members if not m.bot)
            await self.change_presence(activity=discord.Activity(type=discord.ActivityType.watching,
                                                                 name=f"{n} riders 🏍️"))

    async def on_member_remove(self, member):
        if member.guild == self.guild():
            asyncio.create_task(self.modlog.on_member_remove(member))
            if not member.bot:
                self.summary.bump("leaves")
            await self.show_status()
            if not member.bot:
                await self.welcome.left(member)  # REVOKED licence in arrivals
                await self.trades.on_member_left(member)

    # --- activity -------------------------------------------------------------
    def saw(self, member):
        if member.guild == self.guild() and not member.bot:
            self.seen[member.id] = discord.utils.utcnow()
            self.dirty = True

    async def on_message(self, message: discord.Message):
        if isinstance(message.author, discord.Member):
            self.saw(message.author)
        await self.trades.on_message(message)
        await self.media.on_message(message)
        await self.trap.on_message(message)
        await self.levels.on_message(message)

    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        g = self.guild()
        if g and payload.guild_id == g.id:
            self.trades.on_post_edited(g, payload.message_id)  # trades v3: rename the thread after edits

    async def on_scheduled_event_update(self, before, after):
        self.rides.on_event_update(after, self.announce.st)
        if after.status == discord.EventStatus.cancelled:
            await self.announce.event_gone(after.guild, after.id)

    async def on_scheduled_event_delete(self, event):
        await self.announce.event_gone(event.guild, event.id)

    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        g = self.guild()
        if g and payload.guild_id == g.id:
            await self.trades.on_post_deleted(g, payload.message_id)
            asyncio.create_task(self.modlog.on_delete(payload))

    async def on_message_edit(self, before, after):
        if after.guild == self.guild():
            asyncio.create_task(self.modlog.on_edit(before, after))

    async def on_member_ban(self, g, user):
        if g == self.guild():
            asyncio.create_task(self.modlog.on_ban(g, user))

    async def on_member_unban(self, g, user):
        if g == self.guild():
            asyncio.create_task(self.modlog.on_unban(g, user))

    async def on_voice_state_update(self, member, before, after):
        if after.channel and after.channel != before.channel:
            self.saw(member)

    def save_activity(self):
        data = {"since": self.since.isoformat(), "seen": {str(k): v.isoformat() for k, v in self.seen.items()}}
        ACTIVITY.write_text(json.dumps(data))
        self.dirty = False

    # --- names ----------------------------------------------------------------
    async def on_member_join(self, member):
        if member.guild == self.guild() and not member.bot:
            self.summary.bump("joins")
            self.remember(member)
            await self.show_status()
            await self.welcome.joined(member)  # Rider Licence welcome in arrivals

    def remember(self, member):
        """Keep the member's own server name, as long as it isn't a "(@roblox)" one."""
        if not nicknames.SUFFIX.search(member.display_name) and self.names.get(str(member.id)) != member.display_name:
            self.names[str(member.id)] = member.display_name
            nicknames.save_names(self.names)

    async def on_member_update(self, before, after):
        if after.bot or after.guild != self.guild():
            return
        asyncio.create_task(self.modlog.on_member_update(before, after))
        if welcome.verified(after) and not welcome.verified(before):
            await self.welcome.verified_now(after)  # their welcome licence turns VERIFIED
        if before.nick == after.nick:
            return
        if not nicknames.SUFFIX.search(after.display_name):
            self.remember(after)  # they changed their own name: keep it, and the Roblox handle goes back on below
        if after.top_role >= after.guild.me.top_role:
            return  # ranked above the bot: Discord won't let it rename them
        if "BLOXLINK_API_KEY" not in os.environ:
            return
        async with aiohttp.ClientSession() as s:  # trust Bloxlink's link, not whatever is in the nickname
            username = await nicknames.roblox_username(s, after.guild.id, after.id)
        if not username:
            return
        want = nicknames.nickname(nicknames.base_name(self.names, after), username)
        if after.nick != want:  # our own edit comes back here and stops at this check
            old = after.nick
            try:
                await after.edit(nick=want, reason="inspect-bot: ServerName (@RobloxUser)")
                log.info("Renamed %s: %r -> %r", after, old, want)
            except discord.HTTPException as e:
                log.warning("Couldn't rename %s: %s", after, e)

    async def on_guild_join(self, _guild):
        await self.set_up()  # invited while running: add /inspect straight away, no restart needed

    async def set_up(self):
        g = self.guild()
        if not g:
            log.warning("Not in the server yet (GUILD_ID=%s, in %d servers); waiting for the invite",
                        GUILD_ID, len(self.guilds))
            return
        self.tree.copy_global_to(guild=g)
        await self.tree.sync(guild=g)
        log.info("Ready in %s", g.name)

    async def report(self, g: discord.Guild, who: str) -> discord.TextChannel:
        channel = next((c for c in g.text_channels if REPORT_CHANNEL in c.name), None)  # survives an emoji prefix
        if not channel:
            raise RuntimeError(f"No #{REPORT_CHANNEL} channel I can see")
        if not g.chunked:
            await g.chunk()
        automod = await fetch_or_none(g.fetch_automod_rules())
        webhooks = await fetch_or_none(g.webhooks())
        sections = checks.inspect(g, automod=automod, webhooks=webhooks, members_loaded=g.chunked,
                                  activity=(self.seen, self.since), accepted_admin=ACCEPT_ADMIN,
                                  keep_roles=KEEP_ROLES)
        for embed in build_embeds(g, sections, who):
            await channel.send(embed=embed)
        return channel


async def fetch_or_none(coro):
    try:
        return await coro
    except discord.Forbidden:
        return None


def build_embeds(g: discord.Guild, sections: list[checks.Section], who: str) -> list[discord.Embed]:
    counts = {lvl: sum(1 for s in sections for l, _ in s.findings if l == lvl) for lvl in checks.ORDER}
    worst = next((lvl for lvl in (checks.RED, checks.AMBER) if counts[lvl]), checks.GREEN)
    summary = discord.Embed(
        title=f"Server inspection: {g.name}",
        description=f"{checks.ICON[checks.RED]} {counts[checks.RED]} to fix now · "
                    f"{checks.ICON[checks.AMBER]} {counts[checks.AMBER]} to look at · "
                    f"{checks.ICON[checks.GREEN]} {counts[checks.GREEN]} fine\n-# {who}. This report changes "
                    f"nothing; the bot only ever fixes Bloxlink nicknames.",
        colour=COLOUR[worst], timestamp=discord.utils.utcnow())
    out = [summary]
    for s in sections:
        lines = [f"{checks.ICON[l]} {t}" for l, t in sorted(s.findings, key=lambda f: checks.ORDER.index(f[0]))]
        out.append(discord.Embed(title=s.title, description=fit(lines), colour=COLOUR[s.worst]))
    return out


def fit(lines: list[str], limit: int = 4000) -> str:
    """Join lines, dropping the tail with a count if they don't fit in one embed."""
    out, used = [], 0
    for i, line in enumerate(lines):
        line = line if len(line) <= 1000 else line[:997] + "…"
        if used + len(line) + 1 > limit - 40:
            out.append(f"…and {len(lines) - i} more")
            break
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)


bot = InspectBot()


@bot.tree.command(description="Check the server's roles, permissions, bots, channels and safety settings")
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def inspect(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        channel = await bot.report(interaction.guild, f"Asked for by {interaction.user.display_name}")
        await interaction.followup.send(f"Report posted in {channel.mention}.", ephemeral=True)
    except Exception as e:
        log.exception("inspect failed")
        await interaction.followup.send(f"Inspection failed: {e}", ephemeral=True)


@bot.tree.command(name="announce", description="Post an announcement in the DPGS house style (you see a preview first)")
@app_commands.describe(type="What it's about: sets the colour, the ping role and the channel",
                       ping="Ping the role for this type (default: yes)", channel="Post somewhere else instead",
                       everyone="Ping @everyone instead of the role (big news only)")
@app_commands.choices(type=[app_commands.Choice(name=t["name"], value=k) for k, t in announce.TYPES.items()])
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def announce_cmd(interaction: discord.Interaction, type: app_commands.Choice[str], ping: bool = True,
                       channel: discord.TextChannel | None = None, everyone: bool = False):
    """/announce (announce.py): form, ephemeral preview, then Post it."""
    await bot.announce.start(interaction, type.value, ping, channel, everyone)


@bot.tree.command(name="giveaway", description="Start a giveaway (you see a preview first)")
@app_commands.describe(ping="Ping the Giveaways role (default: yes)", channel="Post somewhere else instead")
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def giveaway_cmd(interaction: discord.Interaction, ping: bool = True, channel: discord.TextChannel | None = None):
    """/giveaway (giveaway.py): form, ephemeral preview, then Post it."""
    await bot.giveaways.start(interaction, ping, channel)


@bot.tree.context_menu(name="Manage giveaway")
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def manage_giveaway(interaction: discord.Interaction, message: discord.Message):
    """Message menu › Apps: end now, cancel, or reroll one winner (giveaway.py)."""
    await bot.giveaways.open_manage(interaction, message)


@bot.tree.context_menu(name="Cancel rideout")
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def cancel_rideout(interaction: discord.Interaction, message: discord.Message):
    """Message menu › Apps: cancel a rideout's server event and mark its post (announce.py)."""
    await bot.announce.open_cancel(interaction, message)


@bot.tree.context_menu(name="Give strike")
@app_commands.guild_only()
async def give_strike(interaction: discord.Interaction, member: discord.Member):
    """Member menu > Apps > Give strike: a rideout strike (strikes.py). Higher Ups and above only."""
    await bot.strikes.open_form(interaction, member)



@bot.tree.context_menu(name="Trade ban")
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def trade_ban(interaction: discord.Interaction, member: discord.Member):
    """Member menu › Apps: staff toggle the ⛔ Trade banned role, with a reason (trades2.py)."""
    await bot.trades.open_ban(interaction, member)


@bot.tree.context_menu(name="Trades profile")
@app_commands.guild_only()
async def trades_profile(interaction: discord.Interaction, member: discord.Member):
    """Member menu › Apps: anyone's confirmed trades and trader rank (only you see it)."""
    await interaction.response.send_message(bot.trades.profile(interaction.guild, member), ephemeral=True,
                                            allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="trades", description="Your confirmed trades and trader rank (only you see it)")
@app_commands.guild_only()
async def trades_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(bot.trades.profile(interaction.guild, interaction.user), ephemeral=True,
                                            allowed_mentions=discord.AllowedMentions.none())


@bot.tree.context_menu(name="Give strike")
@app_commands.guild_only()
async def give_strike_msg(interaction: discord.Interaction, message: discord.Message):
    """Message menu > Apps > Give strike: strikes the message's author (same form as the member menu)."""
    member = message.author if isinstance(message.author, discord.Member) else interaction.guild.get_member(message.author.id)
    if not member:
        return await interaction.response.send_message("They're not in the server any more.", ephemeral=True)
    await bot.strikes.open_form(interaction, member)

@bot.tree.context_menu(name="Move to trades-chat")
@app_commands.guild_only()
async def move_to_trades_chat(interaction: discord.Interaction, message: discord.Message):
    """Message menu > Apps: staff move chat out of #trades into #trades-chat (trades2.py)."""
    await bot.trades.move_to_chat(interaction, message)


@bot.tree.context_menu(name="Remove listing")
@app_commands.guild_only()
async def remove_listing(interaction: discord.Interaction, message: discord.Message):
    """Message menu > Apps: staff remove a trade post with a reason (DMed, logged in #trade-log)."""
    await bot.trades.open_remove(interaction, message)


@tasks.loop(time=WEEKLY)
async def weekly():
    if dt.datetime.now(WEEKLY.tzinfo).weekday() != 0:  # Mondays only
        return
    g = bot.guild()
    if g:
        try:
            await bot.report(g, "Weekly check")
        except Exception:
            log.exception("weekly report failed")


@tasks.loop(time=BACKUP_AT)
async def weekly_backup():
    if dt.datetime.now(BACKUP_AT.tzinfo).weekday() != 6:  # Sundays only
        return
    g = bot.guild()
    if g:
        try:
            if not g.chunked:
                await g.chunk()
            log.info("Layout backup saved: %s", snapshot.save(g).name)
        except Exception:
            log.exception("layout backup failed")


@tasks.loop(hours=1)
async def suggestion_tick():
    g = bot.guild()
    if g:
        try:
            await bot.suggestions.tick(g)
            await bot.trades.tick(g)
            await bot.checkins.tick(g)
        except Exception:
            log.exception("suggestions tick failed")


@bot.tree.command(name="rank", description="Your Rider Level card (only you see it)")
@app_commands.guild_only()
async def rank_cmd(interaction: discord.Interaction, member: discord.Member | None = None):
    """Levels (levels.py): the /rank card, for you or another member."""
    await bot.levels.rank(interaction, member)


@bot.tree.command(name="ride", description="Call a ride: ping @Rideouts and see who's in")
@app_commands.guild_only()
async def ride_cmd(interaction: discord.Interaction):
    """Who's riding? (rides.py)."""
    await bot.rides.start(interaction)


garage_cmd = app_commands.Group(name="garage", description="Your bikes and quads", guild_only=True)


@garage_cmd.command(name="add", description="Add a bike or quad to your garage")
async def garage_add(interaction: discord.Interaction, bike: str):
    await bot.garage.add(interaction, bike)


@garage_cmd.command(name="remove", description="Take a bike out of your garage")
async def garage_remove(interaction: discord.Interaction, bike: str):
    await bot.garage.remove(interaction, bike)


@garage_remove.autocomplete("bike")
async def garage_remove_ac(interaction: discord.Interaction, current: str):
    return await bot.garage.complete_mine(interaction, current)


@garage_cmd.command(name="view", description="See your garage, or someone else's (only you see it)")
async def garage_view(interaction: discord.Interaction, member: discord.Member | None = None):
    await bot.garage.view(interaction, member)


@garage_cmd.command(name="find", description="Who owns this bike? (only you see it)")
async def garage_find(interaction: discord.Interaction, bike: str):
    await bot.garage.find(interaction, bike)


@garage_find.autocomplete("bike")
async def garage_find_ac(interaction: discord.Interaction, current: str):
    return await bot.garage.complete_all(interaction, current)


bot.tree.add_command(garage_cmd)


@bot.tree.command(name="rider", description="A rider's DPGS profile card (only you see it)")
@app_commands.guild_only()
async def rider_cmd(interaction: discord.Interaction, member: discord.Member | None = None):
    """Rider profile (garage.py)."""
    await bot.garage.rider(interaction, member)


@bot.tree.command(name="leaderboard", description="Top 10 riders by XP (only you see it)")
@app_commands.guild_only()
async def leaderboard_cmd(interaction: discord.Interaction):
    await bot.levels.leaderboard(interaction)


@tasks.loop(seconds=60)
async def levels_tick():
    g = bot.guild()
    if g:
        try:
            await bot.levels.tick(g)
        except Exception:
            log.exception("levels tick failed")
        try:
            await bot.summary.tick(g)
        except Exception:
            log.exception("summary tick failed")
        try:
            await bot.rides.tick(g)
        except Exception:
            log.exception("rides tick failed")


@tasks.loop(seconds=30)
async def giveaway_tick():
    g = bot.guild()
    if g:
        try:
            await bot.giveaways.tick(g)
        except Exception:
            log.exception("giveaway tick failed")
        try:
            await bot.announce.tick(g)
        except Exception:
            log.exception("rideout event tick failed")


@tasks.loop(minutes=10)
async def save_activity():
    if bot.dirty:
        bot.save_activity()


if __name__ == "__main__":
    bot.run(TOKEN, log_level=logging.INFO, root_logger=True)
