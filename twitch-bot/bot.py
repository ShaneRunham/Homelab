#!/usr/bin/env python3
"""DPGS Twitch bot (PLAN.md). Step 1: connect to chat as the bot account, answer !ping.
Mode lives in mode.txt (off|shane|on, default shane), re-read on every message, so it can be changed without a restart.
Secrets: tokens.json (mode 600, written by auth.py) and the app's client id/secret read from TWITCH_ENV at run time. Never printed."""
import asyncio
import json
import logging
import os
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
NP_FILE = Path(os.environ.get("NP_FILE", HERE / "np.js"))     # pushed from the PC
COMMANDS = core.CommandStore(HERE / "commands.json", reserved=core.BUILTINS)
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


class Bot:
    AVAILABLE = {"help", "commands", "uptime", "followage", "rank", "song", "addcom", "editcom", "delcom"}

    def __init__(self):
        self.ws = None
        self.http = None
        self.throttle = core.Throttle()
        self.cool = core.Cooldowns(5.0)
        self.help_cool = core.Cooldowns(30.0)
        for k, v in SEEDS.items():
            if COMMANDS.get(k) is None:
                COMMANDS.add(k, v)
        self.commands = {"ping": self.cmd_ping, "help": self.cmd_help, "commands": self.cmd_help, "uptime": self.cmd_uptime, "followage": self.cmd_followage, "rank": self.cmd_rank,
                         "song": self.cmd_song, "addcom": self.cmd_addcom, "editcom": self.cmd_editcom, "delcom": self.cmd_delcom}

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
        parsed = core.parse_command(m.text)
        if not parsed:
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
    asyncio.run(Bot().run())
