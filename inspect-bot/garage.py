"""Garage + rider profile (2026-12-01, Shane; rides-plan.md).

/garage add|remove <bike> (free text, up to MAX per member), /garage view [member], /garage find <bike> (who owns one).
/rider [member]: a licence-style card (ridercard.py) with level, trader rank, confirmed trades, rides joined (rides.py
recaps), server rank, battles (later), top bikes and "DPGS since". Everything answers privately; /rider has Share.
State: garage.json (gitignored). Buttons: "rp:share:<uid>".
"""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

import discord

import cards
import levels as lvmod

FILE = Path(__file__).resolve().parent / "garage.json"
MAX = 30
INK, DIM, PINK, AMBER, GREEN = (240, 232, 238), (150, 135, 150), (255, 40, 110), (255, 176, 60), (60, 220, 140)


def norm(bike: str) -> str:
    return re.sub(r"\s+", " ", bike).strip()[:40]


def same(a: str, b: str) -> bool:
    return norm(a).lower() == norm(b).lower()


class Garage:
    def __init__(self, bot):
        self.bot = bot
        self.st = json.loads(FILE.read_text()) if FILE.exists() else {}

    def save(self):
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, indent=1, ensure_ascii=False))
        tmp.replace(FILE)

    def bikes(self, uid: int) -> list[str]:
        return self.st.get(str(uid), [])

    def all_bikes(self) -> list[str]:
        seen = {}
        for lst in self.st.values():
            for b in lst:
                seen.setdefault(b.lower(), b)
        return sorted(seen.values(), key=str.lower)

    # --- /garage ------------------------------------------------------------------------------
    async def add(self, interaction, bike: str):
        b, mine = norm(bike), self.st.setdefault(str(interaction.user.id), [])
        if not b:
            return await interaction.response.send_message("Type a bike name.", ephemeral=True)
        if any(same(b, x) for x in mine):
            return await interaction.response.send_message(f"**{b}** is already in your garage.", ephemeral=True)
        if len(mine) >= MAX:
            return await interaction.response.send_message(f"Your garage is full ({MAX}). Remove one first.", ephemeral=True)
        known = next((x for x in self.all_bikes() if same(x, b)), b)  # match the spelling others used
        mine.append(known)
        self.save()
        await interaction.response.send_message(f"🏍️ **{known}** added. Your garage: {len(mine)} bikes.", ephemeral=True)

    async def remove(self, interaction, bike: str):
        mine = self.bikes(interaction.user.id)
        hit = next((x for x in mine if same(x, bike)), None)
        if not hit:
            return await interaction.response.send_message("That isn't in your garage.", ephemeral=True)
        mine.remove(hit)
        self.save()
        await interaction.response.send_message(f"Removed **{hit}**.", ephemeral=True)

    async def view(self, interaction, member=None):
        member = member or interaction.user
        mine = self.bikes(member.id)
        e = cards.house(cards.GREEN, "🏍️ GARAGE", f"{lvmod.plain(member.display_name)}'s garage · {len(mine)} "
                        f"bike{'s' * (len(mine) != 1)}",
                        (" · ".join(mine) if mine else "Empty so far.") + "\n\n-# `/garage add` · `/garage remove`")
        await interaction.response.send_message(embed=e, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def find(self, interaction, bike: str):
        g = interaction.guild
        owners = [g.get_member(int(u)) for u, lst in self.st.items() if any(same(x, bike) for x in lst)]
        owners = [m for m in owners if m]
        e = cards.house(cards.GREEN, "🔎 GARAGE SEARCH", f"Who's got a {norm(bike)}? · {len(owners)} "
                        f"rider{'s' * (len(owners) != 1)}",
                        (" · ".join(f"**{lvmod.plain(m.display_name)}**" for m in owners) if owners else "Nobody's listed one yet.")
                        + "\n\n-# Ask in their trade thread or DM them")
        await interaction.response.send_message(embed=e, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def complete_mine(self, interaction, current: str):
        return [discord.app_commands.Choice(name=b, value=b) for b in self.bikes(interaction.user.id)
                if current.lower() in b.lower()][:25]

    async def complete_all(self, interaction, current: str):
        return [discord.app_commands.Choice(name=b, value=b) for b in self.all_bikes() if current.lower() in b.lower()][:25]

    # --- /rider -----------------------------------------------------------------------------------
    async def card(self, member: discord.Member) -> bytes:
        bot, g = self.bot, member.guild
        lv = getattr(bot, "levels", None)
        level = lvmod.level_of(lv.xp(member.id))[0] if lv else 0
        rank = lv.position(g, member.id)[0] if lv else 0
        tr = getattr(bot, "trades", None)
        trades = tr.stats(member.id)[0] if tr else 0
        tiers = tr.tier_roles(g) if tr else []
        top = max((k for k, r in enumerate(tiers) if r and r in member.roles), default=-1)
        trader = ["CERTI", "PRO", "BOSS"][top] if top >= 0 else "—"
        rides = bot.rides.rides_of(member.id) if getattr(bot, "rides", None) else 0
        bikes = [b.upper() for b in self.bikes(member.id)]
        shown = bikes[:3] + ([f"+{len(bikes) - 3}"] if len(bikes) > 3 else []) if bikes else ["EMPTY · /garage add"]
        avatar = await member.display_avatar.replace(size=512, format="png").read()
        from ridercard import rider_card
        since = member.joined_at.strftime("%b %Y").upper() if member.joined_at else "?"
        return rider_card(avatar, lvmod.plain(member.display_name),
                          [("LEVEL", str(level), PINK), ("TRADER", trader, AMBER), ("TRADES", str(trades), INK),
                           ("RIDES", str(rides), GREEN), ("SERVER RANK", f"#{rank}", INK), ("BATTLES", "SOON", DIM)],
                          shown, since)

    async def rider(self, interaction, member=None):
        member = member or interaction.user
        await interaction.response.defer(ephemeral=True, thinking=True)
        png = await self.card(member)
        v = None
        if member.id == interaction.user.id:
            v = discord.ui.View()
            v.add_item(discord.ui.Button(label="Share", emoji="📣", custom_id=f"rp:share:{member.id}"))
        await interaction.followup.send(file=discord.File(io.BytesIO(png), "rider.png"), view=v, ephemeral=True)

    async def handle(self, interaction: discord.Interaction) -> bool:
        cid = (interaction.data or {}).get("custom_id", "") if interaction.type == discord.InteractionType.component else ""
        if not cid.startswith("rp:share:"):
            return False
        if str(interaction.user.id) != cid.split(":")[2]:
            await interaction.response.send_message("That's someone else's profile.", ephemeral=True)
            return True
        await interaction.response.defer()
        png = await self.card(interaction.user)
        await interaction.channel.send(f"{lvmod.plain(interaction.user.display_name)}'s rider profile:",
                                       file=discord.File(io.BytesIO(png), "rider.png"),
                                       allowed_mentions=discord.AllowedMentions.none())
        return True
