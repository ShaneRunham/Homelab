"""Trader ranks (trades v3, 2026-11-30, Shane; plan in trades-v3-plan.md).

A trade counts once both people confirmed it (the 🤝 line in a listing's thread). Counting rules:
- the same two people count at most once per UK day;
- a member's count stops at the moment staff upheld a report against them ("frozen");
- ranks need BOTH numbers: confirmed trades and different people traded with.
Ranks only go up by themselves; staff take them away (upheld report, trade ban).
The roles are found by id (kept in trades2.json), so they can be renamed or recoloured in Discord.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

UK = ZoneInfo("Europe/London")
TIERS = [  # (role name when first made, confirmed trades, different people)
    ("🟤 Certi Trader", 10, 5),
    ("⚪ Pro Trader", 25, 10),
    ("🟡 Trade Boss", 50, 15),
]
BAN_ROLE = "⛔ Trade banned"
CONFIRM_HOURS = 48


def counted(trades: list[dict], uid: int, frozen_at: float | None = None) -> list[tuple[int, str]]:
    """(partner, UK day) for each confirmed trade that counts for uid: one per pair per day."""
    seen = []
    for t in sorted(trades, key=lambda t: t.get("done_at", 0)):
        if t["status"] != "confirmed" or uid not in (t["a"], t["b"]):
            continue
        if frozen_at is not None and t["done_at"] > frozen_at:
            continue
        partner = t["b"] if t["a"] == uid else t["a"]
        key = (partner, dt.datetime.fromtimestamp(t["done_at"], UK).date().isoformat())
        if key not in seen:
            seen.append(key)
    return seen


def stats(trades: list[dict], uid: int, frozen_at: float | None = None) -> tuple[int, int]:
    """(confirmed trades that count, different people)."""
    c = counted(trades, uid, frozen_at)
    return len(c), len({p for p, _ in c})


def tier(count: int, people: int) -> int:
    """Index into TIERS of the rank these numbers earn, or -1 for none."""
    best = -1
    for i, (_, need, ppl) in enumerate(TIERS):
        if count >= need and people >= ppl:
            best = i
    return best


def next_step(count: int, people: int) -> str | None:
    """"⚪ Pro Trader · 13 more trades, 4 more people", or None at the top."""
    i = tier(count, people) + 1
    if i >= len(TIERS):
        return None
    name, need, ppl = TIERS[i]
    bits = []
    if count < need:
        bits.append(f"{need - count} more trade{'s' if need - count != 1 else ''}")
    if people < ppl:
        bits.append(f"{ppl - people} more {'person' if ppl - people == 1 else 'people'}")
    return f"{name} · {', '.join(bits)}"


def expired(t: dict, now: float) -> bool:
    return t["status"] == "pending" and now - t["at"] >= CONFIRM_HOURS * 3600
