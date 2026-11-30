"""Ping roles (2026-12-01, Shane): a card in #🔔・roles where members pick which /announce pings they get.

Six roles Shane made (no permissions, not mentionable, below the ranks); the bot gives and takes them (Manage Roles,
its role sits above them). Each button toggles one role and answers privately. Verified members only.
Buttons carry their own ids ("sr:<key>"), so the card keeps working after a restart; no state file.
"""
from __future__ import annotations

import logging

import discord

from announce import EMOJI, FOOTER, LOGO_URL

ROLES = {  # key -> (role name without its emoji, emoji, what it pings for); matches announce.TYPES
    "announcements": ("Announcements", "📣", "Crew news, server updates and heads-ups"),
    "rideouts": ("Rideouts", "🏍️", "When a rideout is on"),
    "battles": ("Battles", "⚔️", "Battles and who's up"),
    "polls": ("Polls", "🗳️", "Have your say on crew decisions"),
    "giveaways": ("Giveaways", "🎉", "New giveaways"),
    "trades": ("Trades", "💱", "Trading news and big drops"),
}
PINK = 0xFF286E
log = logging.getLogger("inspect-bot.selfroles")


def find(g: discord.Guild, key: str):
    name = ROLES[key][0]
    return next((r for r in g.roles if r.name == name or r.name.endswith(" " + name)), None)


def card() -> discord.Embed:
    e = discord.Embed(colour=PINK, title="Pick what you get pinged for",
                      description="Tap a button to turn a ping on, tap it again to turn it off. "
                                  "Only you see the answer.\n\n" +
                                  "\n".join(f"{emo} **{name}** · {what}" for name, emo, what in ROLES.values()))
    e.set_author(name="🔔 PING ROLES")
    e.set_thumbnail(url=LOGO_URL)
    e.set_footer(text=FOOTER, icon_url=LOGO_URL)
    return e


def view() -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    for key, (name, emo, _) in ROLES.items():
        v.add_item(discord.ui.Button(label=name, emoji=emo, custom_id=f"sr:{key}", style=discord.ButtonStyle.secondary))
    return v


class SelfRoles:
    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("sr:") or cid[3:] not in ROLES:
            return False
        m, key = interaction.user, cid[3:]
        role = find(interaction.guild, key)
        await interaction.response.defer(ephemeral=True)  # role changes can take over Discord's 3-second limit
        try:
            if not any(r.name == "Verified" for r in m.roles):
                msg = "Verify first in ✅・verification, then pick your pings here."
            elif not role:
                msg = "That role's missing. Staff have been told."
                log.warning("selfroles: no %s role", key)
            elif role in m.roles:
                await m.remove_roles(role, reason="Ping roles card")
                msg = f"{ROLES[key][1]} **{ROLES[key][0]}** pings off."
            else:
                await m.add_roles(role, reason="Ping roles card")
                msg = f"{ROLES[key][1]} **{ROLES[key][0]}** pings on. {EMOJI['dpgs_yes']}"
            await interaction.followup.send(msg, ephemeral=True)
        except discord.HTTPException:
            log.exception("selfroles: %s failed for %s", key, m)
            await interaction.followup.send("Couldn't change that. Try again in a minute.", ephemeral=True)
        return True
