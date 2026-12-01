"""Weekly summary DM (2026-12-01, Shane): every Sunday at 18:55 UK (before the levels week resets at 19:00) the bot
DMs Shane one message about the past 7 days: joins and leaves, trades, reports, spam trap catches, bans, kicks,
strikes, and the week's top riders. Counts the bot can't read back from other features' state are kept here
(summary.json, gitignored): joins, leaves, trap catches, bans, kicks. Off unless SUMMARY=on.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import discord

import cards

FILE = Path(__file__).resolve().parent / "summary.json"
UK = ZoneInfo("Europe/London")
SEND_AT = (6, 18, 55)  # Sunday 18:55
TO = 000000000000000000  # Shane
WEEK = 7 * 86400
log = logging.getLogger("inspect-bot.summary")


def enabled() -> bool:
    return os.environ.get("SUMMARY", "off") == "on"


def in_week(ts, now) -> bool:
    return ts is not None and now - WEEK <= ts <= now


class Summary:
    def __init__(self, bot):
        self.bot = bot
        self.st = json.loads(FILE.read_text()) if FILE.exists() else {}
        self.st.setdefault("counts", {})
        self.st.setdefault("sent", "")

    def save(self):
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, indent=1))
        tmp.replace(FILE)

    def bump(self, key: str, n: int = 1):
        self.st["counts"][key] = self.st["counts"].get(key, 0) + n
        self.save()

    def build(self, g: discord.Guild, now: float) -> discord.Embed:
        c = self.st["counts"]
        t = getattr(self.bot, "trades", None)
        tst = t.st if t else {"posts": {}, "trades": [], "reports": {}}
        listings = sum(1 for p in tst["posts"].values() if in_week(p.get("at"), now))
        confirmed = sum(1 for x in tst.get("trades", []) if x["status"] == "confirmed" and in_week(x.get("done_at"), now))
        reports = [r for r in tst.get("reports", {}).values() if in_week(r.get("at"), now)]
        upheld = sum(1 for r in reports if r.get("status") == "upheld")
        s = getattr(self.bot, "strikes", None)
        strikes = sum(1 for x in (s.st["items"].values() if s else []) if in_week(x.get("at"), now))
        lv = getattr(self.bot, "levels", None)
        top = lv.ranked(g, lv.st["week"])[:3] if lv else []
        humans = sum(1 for m in g.members if not m.bot)
        verified = sum(1 for m in g.members if not m.bot and any(r.name == "Verified" for r in m.roles))
        start = dt.datetime.fromtimestamp(now - WEEK, UK)
        e = cards.house(cards.STAFF, "📊 WEEKLY SUMMARY", f"{g.name.split('/')[0]} · {start:%-d %b} to "
                        f"{dt.datetime.fromtimestamp(now, UK):%-d %b}",
                        f"**{humans}** members ({verified} verified) · **+{c.get('joins', 0)}** joined · "
                        f"**-{c.get('leaves', 0)}** left",
                        [("💱 Trades", f"{listings} listings · {confirmed} confirmed trades\n"
                                       f"{len(reports)} reports ({upheld} upheld)", True),
                         ("🛡️ Safety", f"{c.get('trap', 0)} caught by the trap\n{c.get('bans', 0)} bans · "
                                       f"{c.get('kicks', 0)} kicks · {strikes} strikes", True),
                         ("🏆 Top riders this week", "\n".join(
                             f"{m_} **{p.display_name}** · {x:,} XP" for m_, (p, x) in zip("🥇🥈🥉", top)) or "No XP yet",
                          False)],
                        footer="DPGS · Sent every Sunday at 18:55")
        return e

    async def tick(self, g: discord.Guild):
        if not enabled():
            return
        now = dt.datetime.now(UK)
        stamp = now.date().isoformat()
        if (now.weekday(), now.hour, now.minute) < SEND_AT or now.weekday() != SEND_AT[0] or self.st["sent"] == stamp:
            return
        self.st["sent"] = stamp
        try:
            user = await self.bot.fetch_user(TO)
            await user.send(embed=self.build(g, time.time()))
            log.info("summary: weekly DM sent")
        except discord.HTTPException as e:
            log.warning("summary: couldn't DM the weekly summary: %s", e)
        self.st["counts"] = {}
        self.save()
