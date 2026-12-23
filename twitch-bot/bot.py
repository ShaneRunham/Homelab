#!/usr/bin/env python3
"""DPGS Twitch bot (PLAN.md). Step 1: connect to chat as the bot account, answer !ping.
Mode lives in mode.txt (off|shane|on, default shane), re-read on every message, so it can be changed without a restart.
Secrets: tokens.json (mode 600, written by auth.py) and the app's client id/secret read from TWITCH_ENV at run time. Never printed."""
import asyncio
import json
import logging
import os
import time
import urllib.parse
from pathlib import Path

import aiohttp

import auth
import core

HERE = Path(__file__).resolve().parent
TOKENS = HERE / "tokens.json"
MODE_FILE = HERE / "mode.txt"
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


class Bot:
    def __init__(self):
        self.ws = None
        self.throttle = core.Throttle()
        self.commands = {"ping": self.cmd_ping}

    async def say(self, text: str):
        if not self.throttle.allow():
            log.warning("throttled, dropped a reply")
            return
        await self.ws.send_str(f"PRIVMSG #{CHANNEL} :{text[:450]}")

    async def cmd_ping(self, m: core.Msg, args: list[str]):
        await self.say(f"@{m.display} pong")

    async def on_message(self, m: core.Msg):
        parsed = core.parse_command(m.text)
        if not parsed or parsed[0] not in self.commands:
            return
        if not core.may_reply(mode(), m):
            log.info("ignored !%s from %s (mode %s)", parsed[0], m.user, mode())
            return
        await self.commands[parsed[0]](m, parsed[1])

    async def session(self):
        async with aiohttp.ClientSession() as s:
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
