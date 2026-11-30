"""Staff log (2026-11-30, Shane): one #🧾・staff-log channel with a thread per kind of log, instead of a channel each.

target(bot, guild, key) returns the thread for that key (reopening it if Discord archived it, making it if it's gone).
Until #staff-log exists it returns the old channel (FALLBACK), so nothing breaks before or during the switch.
"""
from __future__ import annotations

import logging

import discord

CHANNEL = "staff-log"
THREADS = {
    "mod": "🛡️ Mod log",
    "strikes": "⚠️ Strikes",
    "trades": "💱 Trades",
    "trap": "🪤 Spam trap",
    "activity": "🎯 Activity checks",
}
FALLBACK = {"mod": None, "strikes": "strike-log", "trades": "trade-log", "trap": "bot-testing", "activity": "bot-testing"}
log = logging.getLogger("inspect-bot.stafflog")
_ids: dict[str, int] = {}


def find(g: discord.Guild, suffix: str):
    return next((c for c in g.text_channels if c.name.split("・")[-1] == suffix), None)


async def target(bot: discord.Client, g: discord.Guild, key: str):
    ch = find(g, CHANNEL)
    if not ch:
        return find(g, FALLBACK[key]) if FALLBACK[key] else None
    name = THREADS[key]
    th = g.get_thread(_ids.get(key, 0)) or next((t for t in ch.threads if t.name == name), None)
    if not th:
        try:
            async for t in ch.archived_threads(limit=100):
                if t.name == name:
                    th = t
                    break
        except discord.HTTPException:
            pass
    try:
        if th and th.archived:
            await th.edit(archived=False)
        if not th:
            th = await ch.create_thread(name=name, type=discord.ChannelType.public_thread, auto_archive_duration=10080,
                                        reason="Staff log thread")
    except discord.HTTPException as e:
        log.warning("stafflog: thread %s: %s", name, e)
        return ch
    _ids[key] = th.id
    return th
