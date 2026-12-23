#!/usr/bin/env python3
"""DPGS Twitch bot (PLAN.md). Step 1: connect to chat as the bot account, answer !ping.
Mode lives in mode.txt (off|shane|on, default shane), re-read on every message, so it can be changed without a restart.
Secrets: tokens.json (mode 600, written by auth.py) and the app's client id/secret read from TWITCH_ENV at run time. Never printed."""
import asyncio
import json
import logging
import os
import random
from collections import deque
import time
from datetime import datetime, timezone
import urllib.parse
from pathlib import Path

import aiohttp

import auth
import core

HERE = Path(__file__).resolve().parent
TOKENS = HERE / "tokens.json"
MODE_FILE = HERE / "mode.txt"
SR_MODE_FILE = HERE / "sr_mode.txt"      # approve (default) | auto | off
EVENTS = HERE / "events.jsonl"                                  # alerts for the overlay, pulled by the PC
EVENTSUB = "wss://eventsub.wss.twitch.tv/ws"
SUBS = [("channel.follow", "2", lambda b: {"broadcaster_user_id": b, "moderator_user_id": b}),
        ("channel.subscribe", "1", lambda b: {"broadcaster_user_id": b}),
        ("channel.subscription.message", "1", lambda b: {"broadcaster_user_id": b}),
        ("channel.subscription.gift", "1", lambda b: {"broadcaster_user_id": b}),
        ("channel.raid", "1", lambda b: {"to_broadcaster_user_id": b})]
NP_FILE = Path(os.environ.get("NP_FILE", HERE / "np.js"))     # pushed from the PC
COMMANDS = core.CommandStore(HERE / "commands.json", reserved=core.BUILTINS)
SR_MAX_MS = 8 * 60 * 1000    # !sr refuses songs longer than this
SEEDS = {"discord": "💬 Join the DPGS Discord: https://discord.gg/Bk5pVtDrnp",
         "socials": "🔗 Shane's links: https://guns.lol/topdog69"}
CHANNEL = os.environ.get("TWITCH_CHANNEL", "shanerunhamofficial").lower()
IRC = "wss://irc-ws.chat.twitch.tv:443"
log = logging.getLogger("twitchbot")


def mode() -> str:
    try:
        return MODE_FILE.read_text().strip().lower() or "shane"
    except OSError:
        return "shane"


def sr_mode() -> str:
    try:
        v = SR_MODE_FILE.read_text().strip().lower()
    except OSError:
        return "approve"
    return v if v in ("approve", "auto", "off") else "approve"


def load_tokens() -> dict:
    return json.loads(TOKENS.read_text())


async def refresh(s: aiohttp.ClientSession, role: str = "bot") -> str:
    """Swap the refresh token for a new access token and store both. Returns the new access token."""
    store = load_tokens()
    cid, secret = auth.client()
    async with s.post("https://id.twitch.tv/oauth2/token", data={
            "client_id": cid, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": store[role]["refresh"]}) as r:
        if r.status != 200:
            raise RuntimeError(f"token refresh failed: HTTP {r.status}")
        tok = await r.json()
    store[role].update(access=tok["access_token"], refresh=tok["refresh_token"], expires_at=int(time.time()) + int(tok["expires_in"]))
    tmp = TOKENS.with_suffix(".tmp")
    tmp.write_text(json.dumps(store))
    os.chmod(tmp, 0o600)
    tmp.replace(TOKENS)
    log.info("refreshed the %s token", role)
    return tok["access_token"]


async def access(s: aiohttp.ClientSession) -> tuple[str, str]:
    t = load_tokens()["bot"]
    if t["expires_at"] - time.time() < 600:
        return t["login"], await refresh(s)
    return t["login"], t["access"]


async def app_token(s: aiohttp.ClientSession, cache={}) -> str:
    if cache.get("exp", 0) < time.time() + 60:
        cid, secret = auth.client()
        async with s.post("https://id.twitch.tv/oauth2/token", data={"client_id": cid, "client_secret": secret, "grant_type": "client_credentials"}) as r:
            if r.status != 200:
                raise RuntimeError(f"app token failed: HTTP {r.status}")
            t = await r.json()
        cache.update(tok=t["access_token"], exp=time.time() + t["expires_in"])
    return cache["tok"]


async def role_token(s: aiohttp.ClientSession, role: str) -> str:
    t = load_tokens()[role]
    return await refresh(s, role) if t["expires_at"] - time.time() < 600 else t["access"]


def push_alert(event_id: str, alert: dict) -> None:
    """Append one alert to events.jsonl (kept to the last 100 lines)."""
    lines = EVENTS.read_text().splitlines() if EVENTS.exists() else []
    lines.append(json.dumps({"id": event_id, "ts": int(time.time() * 1000), **alert}, ensure_ascii=False))
    tmp = EVENTS.with_suffix(".tmp")
    tmp.write_text("\n".join(lines[-100:]) + "\n")
    tmp.replace(EVENTS)


async def eventsub_session(s: aiohttp.ClientSession, seen: set):
    cid, _ = auth.client()
    token = await role_token(s, "broadcaster")
    headers = {"Client-Id": cid, "Authorization": f"Bearer {token}"}
    async with s.get("https://api.twitch.tv/helix/users", params={"login": CHANNEL}, headers=headers) as r:
        bid = (await r.json())["data"][0]["id"]
    async with s.ws_connect(EVENTSUB) as ws:
        keepalive = 40
        while True:
            frame = await ws.receive(timeout=keepalive + 15)
            if frame.type != aiohttp.WSMsgType.TEXT:
                return
            msg = json.loads(frame.data)
            meta = msg["metadata"]
            kind = meta["message_type"]
            if kind == "session_welcome":
                sid = msg["payload"]["session"]["id"]
                keepalive = msg["payload"]["session"].get("keepalive_timeout_seconds") or 10
                for typ, ver, cond in SUBS:
                    async with s.post("https://api.twitch.tv/helix/eventsub/subscriptions", headers=headers, json={
                            "type": typ, "version": ver, "condition": cond(bid), "transport": {"method": "websocket", "session_id": sid}}) as r:
                        if r.status != 202:
                            log.warning("eventsub subscribe %s failed: HTTP %s", typ, r.status)
                log.info("eventsub connected")
            elif kind == "session_reconnect":
                return          # the caller reconnects and subscribes again
            elif kind == "notification":
                if meta["message_id"] in seen:
                    continue
                seen.add(meta["message_id"])
                a = core.alert_from_event(meta["subscription_type"], msg["payload"]["event"])
                if a and a["name"]:
                    push_alert(meta["message_id"], a)
                    log.info("alert: %s", a["type"])


async def eventsub_run():
    seen: set = set()
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                await eventsub_session(s, seen)
        except Exception as e:
            log.error("eventsub ended: %s: %s", type(e).__name__, e)
        await asyncio.sleep(10)


class Bot:
    AVAILABLE = {"help", "commands", "uptime", "followage", "rank", "song", "sr", "skip", "srmode", "requests", "approve", "reject", "shoutout", "purge", "roll", "8ball", "game", "testalert", "addcom", "editcom", "delcom"}

    def __init__(self):
        self.ws = None
        self.http = None
        self.recent = deque(maxlen=200)     # (message id, login) of the last 200 chat messages, memory only
        self.throttle = core.Throttle()
        self.cool = core.Cooldowns(5.0)
        self.help_cool = core.Cooldowns(30.0)
        self.sr_cool = core.Cooldowns(60.0)
        self.sr_hist: dict[str, list[float]] = {}
        self.pending: list[dict] = []        # requests waiting for a mod: {id, name, artist, user, ts}
        for k, v in SEEDS.items():
            if COMMANDS.get(k) is None:
                COMMANDS.add(k, v)
        self.commands = {"ping": self.cmd_ping, "help": self.cmd_help, "commands": self.cmd_help, "uptime": self.cmd_uptime, "followage": self.cmd_followage, "rank": self.cmd_rank,
                         "song": self.cmd_song, "sr": self.cmd_sr, "srmode": self.cmd_srmode, "requests": self.cmd_requests, "approve": self.cmd_approve, "reject": self.cmd_reject, "shoutout": self.cmd_shoutout, "purge": self.cmd_purge, "roll": self.cmd_roll, "8ball": self.cmd_8ball, "game": self.cmd_game, "skip": self.cmd_skip, "testalert": self.cmd_testalert, "addcom": self.cmd_addcom, "editcom": self.cmd_editcom, "delcom": self.cmd_delcom}

    async def say(self, text: str):
        if not self.throttle.allow():
            log.warning("throttled, dropped a reply")
            return
        rid = getattr(self, "reply_to", None)   # threads the reply under the viewer's message
        await self.ws.send_str((f"@reply-parent-msg-id={rid} " if rid else "") + f"PRIVMSG #{CHANNEL} :{text[:450]}")

    async def cmd_ping(self, m: core.Msg, args: list[str]):
        await self.say("🏓 pong")

    async def cmd_help(self, m, args):
        if not self.help_cool.ready("help"):
            return
        if args and args[0].lower().lstrip("!") == "mods":
            if m.is_mod or m.is_broadcaster:
                await self.say(core.help_line(self.AVAILABLE, COMMANDS.data, mods=True))
        elif args:
            await self.say(core.help_for(args[0], COMMANDS.data))
        else:
            await self.say(core.help_line(self.AVAILABLE, COMMANDS.data))

    async def cmd_uptime(self, m, args):
        cid, _ = auth.client()
        tok = await app_token(self.http)
        async with self.http.get("https://api.twitch.tv/helix/streams", params={"user_login": CHANNEL},
                                 headers={"Client-Id": cid, "Authorization": f"Bearer {tok}"}) as r:
            data = (await r.json()).get("data", []) if r.status == 200 else None
        if data is None:
            return await self.say("⚠️ Couldn't check that right now.")
        if not data:
            return await self.say("⏱️ The stream isn't live right now.")
        start = datetime.fromisoformat(data[0]["started_at"].replace("Z", "+00:00"))
        await self.say(f"⏱️ Live for {core.human_duration((datetime.now(timezone.utc) - start).total_seconds())}.")

    async def cmd_followage(self, m, args):
        uid, rid = m.tags.get("user-id"), m.tags.get("room-id")
        if m.is_broadcaster:
            return await self.say("💜 You're the streamer!")
        cid, _ = auth.client()
        tok = await role_token(self.http, "broadcaster")
        async with self.http.get("https://api.twitch.tv/helix/channels/followers", params={"broadcaster_id": rid, "user_id": uid},
                                 headers={"Client-Id": cid, "Authorization": f"Bearer {tok}"}) as r:
            data = (await r.json()).get("data", []) if r.status == 200 else None
        if data is None:
            return await self.say("⚠️ Couldn't check that right now.")
        if not data:
            return await self.say(f"💜 {m.display} isn't following yet.")
        since = datetime.fromisoformat(data[0]["followed_at"].replace("Z", "+00:00"))
        await self.say(f"💜 {m.display} has followed for {core.human_duration((datetime.now(timezone.utc) - since).total_seconds())}.")

    async def cmd_rank(self, m, args):
        if not self.cool.ready("rank:" + m.user):
            return
        try:
            p = await asyncio.create_subprocess_exec(
                "ssh", "-i", str(Path.home() / ".ssh/rank_ed25519"), "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
                "ubuntu@169.58.51.84", m.user, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            out, _ = await asyncio.wait_for(p.communicate(), 15)
            d = json.loads(out)
        except Exception as e:
            log.warning("rank lookup failed: %s", type(e).__name__)
            return await self.say("⚠️ Couldn't check that right now.")
        if d.get("error") == "unlinked":
            return await self.say("🏍️ Link your accounts first: type /stream link in the DPGS Discord (!discord).")
        if "level" not in d:
            return await self.say("⚠️ Couldn't check that right now.")
        badge = f" • {d['badge']}" if d.get("badge") else ""
        await self.say(f"🏍️ {m.display}: Level {d['level']}{badge} • #{d['rank']} of {d['members']} • {d['into']:,}/{d['need']:,} XP to next level")

    async def music(self, method: str, path: str, **kw):
        """Call the PC's Apple Music remote through the reverse tunnel. None if the PC (or the tunnel) is off."""
        try:
            async with self.http.request(method, "http://127.0.0.1:5406" + path, timeout=aiohttp.ClientTimeout(total=10), **kw) as r:
                return await r.json() if r.status == 200 else False
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return None

    async def cmd_sr(self, m, args):
        q = " ".join(args).strip()[:80]
        if sr_mode() == "off":
            return await self.say("🎶 Song requests are closed right now.")
        if not q:
            return await self.say("🎶 Request a song from Shane's library: !sr <song or artist>")
        if not self.sr_cool.ready(m.user):
            return
        found = await self.music("GET", "/api/search", params={"q": q})
        if found is None:
            return await self.say("🎶 Song requests are offline right now.")
        if not found:
            return await self.say(f"🎶 Couldn't find \"{q}\" in the library.")
        song = next((x for x in found if 0 < x.get("ms", 0) <= SR_MAX_MS), None)
        if not song:
            return await self.say(f"🎶 That one's too long (songs can be up to {SR_MAX_MS // 60000} minutes).")
        now = time.time()
        hist = self.sr_hist.setdefault(m.user, [])
        hist[:] = [t for t in hist if now - t < 1800]
        if len(hist) >= 3 and not self._mod_only(m):
            return await self.say("🎶 You've used your 3 requests for now, try again in a while.")
        if sr_mode() == "approve" and not self._mod_only(m):
            self.pending[:] = [p for p in self.pending if now - p["ts"] < 3600]
            if len(self.pending) >= 15:
                return await self.say("🎶 Too many requests waiting, try again in a bit.")
            hist.append(now)
            self.pending.append({**song, "user": m.display, "ts": now})
            return await self.say(f"📝 Request added: {song['name']} • {song['artist']} (waiting for approval)")
        res = await self.music("POST", "/api/queue", json={"id": song["id"], "max": 10})
        if not res:
            return await self.say("🎶 Song requests are offline right now.")
        if res.get("full"):
            return await self.say("🎶 The queue is full, try again in a bit.")
        hist.append(now)
        await self.say(f"🎶 Queued: {song['name']} • {song['artist']}" + (f" ({res['ahead']} ahead)" if res["ahead"] else ""))

    async def cmd_srmode(self, m, args):
        if not self._mod_only(m):
            return
        if not args or args[0].lower() not in ("approve", "auto", "off"):
            return await self.say(f"🎶 Requests are on '{sr_mode()}'. Use !srmode approve|auto|off")
        SR_MODE_FILE.write_text(args[0].lower())
        await self.say(f"🎶 Song requests: {args[0].lower()}")

    async def cmd_requests(self, m, args):
        if not self._mod_only(m):
            return
        if not self.pending:
            return await self.say("📝 No requests waiting.")
        shown = "  ".join(f"{i}) {p['name']} • {p['artist']} ({p['user']})" for i, p in enumerate(self.pending, 1))
        await self.say(("📝 " + shown)[:420] + " — !approve n / !reject n")

    def _pick(self, args):
        """Requests chosen by '3', 'all' or nothing (the oldest)."""
        if args and args[0].lower() == "all":
            return list(self.pending)
        n = int(args[0]) if args and args[0].isdigit() else 1
        return [self.pending[n - 1]] if 1 <= n <= len(self.pending) else []

    async def cmd_approve(self, m, args):
        if not self._mod_only(m):
            return
        chosen = self._pick(args)
        if not chosen:
            return await self.say("📝 Nothing waiting with that number.")
        for p in chosen:
            res = await self.music("POST", "/api/queue", json={"id": p["id"], "max": 10})
            if not res or res.get("full"):
                return await self.say("🎶 Couldn't queue it (queue full or the PC is off).")
            self.pending.remove(p)
        await self.say("✅ Queued: " + ", ".join(f"{p['name']} ({p['user']})" for p in chosen))

    async def cmd_reject(self, m, args):
        if not self._mod_only(m):
            return
        chosen = self._pick(args)
        if not chosen:
            return await self.say("📝 Nothing waiting with that number.")
        for p in chosen:
            self.pending.remove(p)
        await self.say(f"🗑️ Removed {len(chosen)} request{'' if len(chosen) == 1 else 's'}.")

    async def cmd_skip(self, m, args):
        if self._mod_only(m) and await self.music("POST", "/api/cmd", json={"cmd": "next"}):
            await self.say("⏭️ Skipped.")

    async def helix(self, path: str, **params):
        cid, _ = auth.client()
        tok = await app_token(self.http)
        async with self.http.get("https://api.twitch.tv/helix/" + path, params=params,
                                 headers={"Client-Id": cid, "Authorization": f"Bearer {tok}"}) as r:
            return (await r.json()).get("data", []) if r.status == 200 else None

    async def channel_game(self, login: str):
        """(display name, game) of a channel, or None if the lookup failed / no such user."""
        u = await self.helix("users", login=login)
        if not u:
            return None
        c = await self.helix("channels", broadcaster_id=u[0]["id"])
        return u[0]["display_name"], (c[0].get("game_name") if c else "") or ""

    async def cmd_shoutout(self, m, args):
        if not self._mod_only(m) or not args:
            return
        login = args[0].lower().lstrip("@")
        if not core.LOGIN_RE.match(login):
            return await self.say("Usage: !shoutout <twitch name>")
        info = await self.channel_game(login)
        if not info:
            return await self.say(f"⚠️ Couldn't find {login} on Twitch.")
        name, game = info
        await self.say(f"📣 Go check out {name}!" + (f" They were last playing {game}." if game else "") + f" https://twitch.tv/{login}")

    async def cmd_purge(self, m, args):
        """!purge clears chat; !purge <name> removes that person's messages (a 1-second timeout). Uses the broadcaster token."""
        if not self._mod_only(m):
            return
        rid = m.tags.get("room-id")
        cid, _ = auth.client()
        tok = await role_token(self.http, "broadcaster")
        H = {"Client-Id": cid, "Authorization": f"Bearer {tok}"}
        q = {"broadcaster_id": rid, "moderator_id": rid}
        if not args:
            mine = {m.tags.get("id")}      # keep the !purge message itself
            n = 0
            for mid, user in list(self.recent):
                if mid in mine:
                    continue
                async with self.http.delete("https://api.twitch.tv/helix/moderation/chat", params={**q, "message_id": mid}, headers=H) as r:
                    n += r.status == 204      # mods' and the streamer's own messages can't be deleted
            self.recent.clear()
            async with self.http.delete("https://api.twitch.tv/helix/moderation/chat", params=q, headers=H) as r:
                ok = r.status == 204
            return await self.say(f"🧹 Chat cleared ({n} messages deleted)." if ok else "⚠️ Couldn't clear chat.")
        login = args[0].lower().lstrip("@")
        if not core.LOGIN_RE.match(login):
            return await self.say("Usage: !purge or !purge <name>")
        u = await self.helix("users", login=login)
        if not u or u[0]["id"] == rid:
            return await self.say(f"⚠️ Can't purge {login}.")
        async with self.http.post("https://api.twitch.tv/helix/moderation/bans", params=q, headers=H,
                                  json={"data": {"user_id": u[0]["id"], "duration": 1, "reason": "purge"}}) as r:
            ok = r.status == 200
        await self.say(f"🧹 Cleared {u[0]['display_name']}'s messages." if ok else f"⚠️ Couldn't purge {login} (mods can't be purged).")

    async def cmd_roll(self, m, args):
        sides = core.parse_roll(args)
        if sides is None:
            return await self.say("🎲 Usage: !roll or !roll 20 (a number from 2 to 1000)")
        await self.say(f"🎲 {m.display} rolled a {random.randint(1, sides)} (d{sides})")

    async def cmd_8ball(self, m, args):
        if not args:
            return await self.say("🎱 Ask a question: !8ball <question>")
        await self.say(f"🎱 {random.choice(core.EIGHTBALL)}")

    async def cmd_game(self, m, args):
        info = await self.channel_game(CHANNEL)
        if not info:
            return await self.say("⚠️ Couldn't check that right now.")
        await self.say(f"🎮 Playing {info[1]}" if info[1] else "🎮 No game set right now.")

    async def cmd_testalert(self, m, args):
        if not m.is_broadcaster:
            return
        kind = (args[0] if args else "follow").lower()
        if kind not in ("follow", "sub", "raid", "gift"):
            return await self.say("Usage: !testalert follow|sub|raid|gift [name]")
        extra = {"follow": "", "sub": "", "raid": "25 viewers", "gift": "5 subs"}[kind]
        push_alert(f"test-{time.time()}", {"type": kind, "name": " ".join(args[1:]) or "TestViewer", "extra": extra})
        await self.say("🔔 Test alert sent to the stream.")

    async def cmd_song(self, m, args):
        try:
            np = core.parse_np(NP_FILE.read_text())
        except OSError:
            np = None
        await self.say(core.song_line(np))

    def _mod_only(self, m) -> bool:
        return m.is_mod or m.is_broadcaster

    async def cmd_addcom(self, m, args):
        if self._mod_only(m) and args:
            err = COMMANDS.add(args[0].lower().lstrip("!"), " ".join(args[1:]))
            await self.say("✅ " + (err or f"added !{args[0].lower().lstrip('!')}"))

    async def cmd_editcom(self, m, args):
        if self._mod_only(m) and args:
            err = COMMANDS.edit(args[0].lower().lstrip("!"), " ".join(args[1:]))
            await self.say("✅ " + (err or f"updated !{args[0].lower().lstrip('!')}"))

    async def cmd_delcom(self, m, args):
        if self._mod_only(m) and args:
            err = COMMANDS.delete(args[0].lower().lstrip("!"))
            await self.say("✅ " + (err or f"removed !{args[0].lower().lstrip('!')}"))

    async def on_message(self, m: core.Msg):
        if m.tags.get("id"):
            self.recent.append((m.tags["id"], m.user))
        parsed = core.parse_command(m.text)
        if not parsed:
            if m.tags.get("first-msg") == "1" and core.may_reply(mode(), m):
                self.reply_to = m.tags.get("id")
                await self.say(f"👋 Welcome in, {m.display}! Type !help to see what I can do, or !discord to join the crew.")
            return
        name, args = parsed
        handler = self.commands.get(name)
        custom = None if handler else COMMANDS.get(name)
        if not handler and custom is None:
            return
        if not core.may_reply(mode(), m):
            log.info("ignored !%s from %s (mode %s)", name, m.user, mode())
            return
        self.reply_to = m.tags.get("id")
        if handler:
            await handler(m, args)
        elif self.cool.ready(name):
            await self.say(custom)

    async def session(self):
        async with aiohttp.ClientSession() as s:
            self.http = s
            login, token = await access(s)
            async with s.ws_connect(IRC, heartbeat=None) as ws:
                self.ws = ws
                for line in ("CAP REQ :twitch.tv/tags twitch.tv/commands", f"PASS oauth:{token}", f"NICK {login}", f"JOIN #{CHANNEL}"):
                    await ws.send_str(line)
                async for frame in ws:
                    if frame.type != aiohttp.WSMsgType.TEXT:
                        break
                    for raw in frame.data.split("\r\n"):
                        p = core.parse_irc(raw)
                        if not p:
                            continue
                        if p["cmd"] == "PING":
                            await ws.send_str("PONG :" + (p["trailing"] or "tmi.twitch.tv"))
                        elif p["cmd"] == "RECONNECT":
                            return
                        elif p["cmd"] == "NOTICE" and "authentication failed" in (p["trailing"] or "").lower():
                            await refresh(s)
                            return
                        elif p["cmd"] == "366":
                            log.info("joined #%s as %s (mode %s)", CHANNEL, login, mode())
                        else:
                            m = core.to_msg(p)
                            if m and m.user != login:
                                await self.on_message(m)

    async def run(self):
        while True:
            try:
                await self.session()
            except Exception as e:   # never log tokens: only the exception type and message from our own code
                log.error("session ended: %s: %s", type(e).__name__, e)
            await asyncio.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    async def main():
        await asyncio.gather(Bot().run(), eventsub_run())
    asyncio.run(main())
