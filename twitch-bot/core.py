"""Pure helpers for the DPGS Twitch bot (no network, no Twitch account needed): IRC line parsing, command parsing,
the send throttle and the off/shane/on reply rule. See PLAN.md."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

PREFIX = "!"


@dataclass
class Msg:
    user: str                    # login name, lower case
    display: str
    text: str
    channel: str
    badges: set = field(default_factory=set)   # names only: broadcaster, moderator, subscriber, vip...
    tags: dict = field(default_factory=dict)

    @property
    def is_broadcaster(self) -> bool:
        return "broadcaster" in self.badges

    @property
    def is_mod(self) -> bool:
        return "moderator" in self.badges or self.is_broadcaster


def _unescape(v: str) -> str:
    return (v.replace("\\s", " ").replace("\\:", ";").replace("\\r", "\r").replace("\\n", "\n").replace("\\\\", "\\"))


def parse_irc(line: str) -> dict | None:
    """One raw IRC line -> {'tags','prefix','cmd','params','trailing'}; None for an empty line."""
    line = line.rstrip("\r\n")
    if not line:
        return None
    tags: dict = {}
    if line.startswith("@"):
        raw, _, line = line.partition(" ")
        for kv in raw[1:].split(";"):
            k, _, v = kv.partition("=")
            tags[k] = _unescape(v)
    prefix = ""
    if line.startswith(":"):
        prefix, _, line = line[1:].partition(" ")
    trailing = None
    if " :" in line:
        line, _, trailing = line.partition(" :")
    elif line.startswith(":"):
        line, trailing = "", line[1:]
    parts = line.split()
    return {"tags": tags, "prefix": prefix, "cmd": parts[0] if parts else "", "params": parts[1:], "trailing": trailing}


def to_msg(parsed: dict | None) -> Msg | None:
    """A PRIVMSG line -> Msg, anything else (PING, JOIN, NOTICE...) -> None."""
    if not parsed or parsed["cmd"] != "PRIVMSG" or parsed["trailing"] is None or not parsed["params"]:
        return None
    tags = parsed["tags"]
    login = parsed["prefix"].split("!", 1)[0].lower()
    badges = {b.split("/", 1)[0] for b in tags.get("badges", "").split(",") if b}
    return Msg(user=login, display=tags.get("display-name") or login, text=parsed["trailing"],
               channel=parsed["params"][0].lstrip("#").lower(), badges=badges, tags=tags)


def parse_command(text: str) -> tuple[str, list[str]] | None:
    """'!SR some song' -> ('sr', ['some', 'song']); not a command -> None."""
    text = text.strip()
    if len(text) < 2 or not text.startswith(PREFIX) or text[1].isspace():
        return None
    head, *args = text[1:].split()
    return head.lower(), args


class Throttle:
    """Sliding window: at most `limit` sends per `window` seconds (Twitch allows 20 per 30 s; we stay under it at 15)."""

    def __init__(self, limit: int = 15, window: float = 30.0):
        self.limit, self.window, self.sent = limit, window, deque()

    def allow(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        while self.sent and now - self.sent[0] >= self.window:
            self.sent.popleft()
        if len(self.sent) >= self.limit:
            return False
        self.sent.append(now)
        return True


def may_reply(mode: str, m: Msg) -> bool:
    """off: never. shane: only the broadcaster and mods (the preview). on: everyone."""
    mode = (mode or "off").strip().lower()
    if mode == "on":
        return True
    if mode == "shane":
        return m.is_mod
    return False
