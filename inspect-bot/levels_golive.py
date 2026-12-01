"""One-off (2026-12-03 20:00, user timer levels-golive.timer; Shane asked 2026-11-30): check the silent levels run and,
if it looks healthy, switch levels on. Always DMs Shane the result. Safe to run twice (it skips what's done).

Checks: inspect-bot is running; no levels errors in its log since LEVELS=silent; at least MIN_EARNERS members earned XP
this week; nobody earned more than MAX_WEEK XP (something's wrong if so); the /rank card renders.
Go-live: makes the 4 badge roles (no colour, no permissions) above the trader ranks, sets LEVELS=on in .env, restarts
the bot. The bot then gives everyone their badge (levels.py, once) and holds level-up posts until Arcane is kicked.
"""
import asyncio
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import discord
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
load_dotenv(HERE / ".env")
import levels  # noqa: E402

SHANE = 000000000000000000
SINCE = "2026-11-30 23:02"
MIN_EARNERS, MAX_WEEK = 5, 20000
ORDER = ["Unverified", "⛔ Trade banned", "Supporter", "Verified", "🟤 Certi Trader", "⚪ Pro Trader", "🟡 Trade Boss"] + \
        [name for _, name in levels.BADGES]


def checks() -> list[str]:
    bad = []
    if subprocess.run(["systemctl", "--user", "is-active", "--quiet", "inspect-bot"]).returncode:
        bad.append("the bot (inspect-bot) isn't running")
    logtext = subprocess.run(["journalctl", "--user", "-u", "inspect-bot", "--since", SINCE, "--no-pager", "-o", "cat"],
                             capture_output=True, text=True).stdout
    errs = [l for l in logtext.splitlines() if re.search(r"levels tick failed|inspect-bot\.levels.*(ERROR|WARNING)", l)]
    if errs:
        bad.append(f"{len(errs)} levels errors in the log, e.g. `{errs[-1][-120:]}`")
    st = json.loads(levels.FILE.read_text()) if levels.FILE.exists() else {}
    week = st.get("week", {})
    earners = sum(1 for x in week.values() if x > 0)
    if earners < MIN_EARNERS:
        bad.append(f"only {earners} members earned XP this week (need {MIN_EARNERS})")
    if week and max(week.values()) > MAX_WEEK:
        bad.append(f"someone earned {max(week.values()):,} XP this week, which looks wrong")
    try:
        from rankcard import rank_card
        icon = (HERE / "assets" / "server_icon.png").read_bytes()
        rank_card(icon, "TEST", 12, 100, 1820, 3, 42, 11960, "STREET RIDER", 1402)
    except Exception as e:  # noqa: BLE001
        bad.append(f"the /rank card failed to draw: {e}")
    return bad


async def run():
    bad = checks()
    i = discord.Intents.none(); i.guilds = True; i.members = True
    c = discord.Client(intents=i)
    result = {}

    @c.event
    async def on_ready():
        try:
            g = c.get_guild(int(os.environ["GUILD_ID"]))
            dm = await (await c.fetch_user(SHANE)).create_dm()
            if bad:
                await dm.send("## 📈 Levels: NOT switched on\nThe silent run didn't pass these checks, so nothing changed:\n"
                              + "\n".join(f"- {b}" for b in bad) + "\n-# Ask Claude to look at it.")
                result["ok"] = False
                return
            for _, name in levels.BADGES:
                if not discord.utils.get(g.roles, name=name):
                    await g.create_role(name=name, colour=discord.Colour.default(), permissions=discord.Permissions.none(),
                                        mentionable=False, reason="Levels badge (auto go-live)")
            roles = await g.fetch_roles()
            me = await g.fetch_member(c.user.id)
            moving = [next(r for r in roles if r.name == n) for n in ORDER if any(r.name == n for r in roles)]
            below = sorted([r for r in roles if 0 < r.position < me.top_role.position and r not in moving],
                           key=lambda r: (r.position, r.id))
            stack = moving + [r for r in below if not r.managed]
            for r in sorted([r for r in below if r.managed], key=lambda r: r.position):
                stack.insert(min(max(r.position - 1, 0), len(stack)), r)
            try:  # cosmetic only; never block the switch-on over it
                await g.edit_role_positions({r: k + 1 for k, r in enumerate(stack) if not r.managed},
                                            reason="Levels badges next to the trader ranks")
            except discord.HTTPException as ex:
                print("role order not changed:", ex)
            env = (HERE / ".env").read_text()
            env = re.sub(r"(?m)^LEVELS=.*$", "LEVELS=on", env) if re.search(r"(?m)^LEVELS=", env) else env + "\nLEVELS=on\n"
            (HERE / ".env").write_text(env)
            st = json.loads(levels.FILE.read_text())
            qualifying = sum(1 for x in st["xp"].values() if levels.badge_for(levels.level_of(x)[0]) >= 0)
            arcane = levels.arcane_here(g)
            await dm.send("## 📈 Levels switched ON ✅\nThe silent run passed every check, so:\n"
                          "- 4 badge roles made (no colour); about " + str(qualifying) + " members get theirs in the next minute\n"
                          "- Sunday top riders is on (19:00 in #main-chat)\n"
                          + ("- Level-up posts are **waiting for Arcane to go**. Kick Arcane and they start by themselves\n"
                             if arcane else "- Level-up posts are on\n")
                          + "\n**Next:** kick Arcane, then tell Claude \"post the levels announcement\" (the draft is ready).")
            result["ok"] = True
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            await c.close()

    await c.start(os.environ["INSPECT_BOT_TOKEN"])
    if result.get("ok"):
        subprocess.run(["systemctl", "--user", "restart", "inspect-bot"])
    print("levels go-live:", "switched on" if result.get("ok") else f"not switched on: {bad}")


if __name__ == "__main__":
    asyncio.run(run())
