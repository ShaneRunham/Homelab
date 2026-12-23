"""Pure helpers for the DPGS Twitch bot (no network, no Twitch account needed): IRC line parsing, command parsing,
the send throttle and the off/shane/on reply rule. See PLAN.md."""
from __future__ import annotations

import json
import os
import re
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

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


# ---------------------------------------------------------------- step 2: commands, cooldowns, helpers
NAME_RE = re.compile(r"^[a-z0-9_]{1,20}$")
MAX_TEXT = 400


class CommandStore:
    """Custom text commands in a JSON file ({"discord": "..."}). Mods add/edit/delete them from chat.
    Safety: the bot is a mod, so a command whose text starts with / or . would run as a Twitch slash command
    (/ban, /timeout...). Those are refused, as are control characters and built-in names."""

    def __init__(self, path: Path, reserved=()):
        self.path, self.reserved = Path(path), set(reserved)
        self.data: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}

    def get(self, name: str) -> str | None:
        return self.data.get(name)

    def check(self, name: str, text: str | None = None) -> str:
        """'' if fine, else the reason (shown to the mod)."""
        if not NAME_RE.match(name):
            return "names are 1-20 letters, digits or _"
        if name in self.reserved:
            return f"!{name} is built in"
        if text is not None:
            if not text.strip():
                return "the text is empty"
            if text.lstrip()[0] in "/.":
                return "text can't start with / or ."
            if len(text) > MAX_TEXT or any(ord(c) < 32 for c in text):
                return f"text must be one line, up to {MAX_TEXT} characters"
        return ""

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False))
        tmp.replace(self.path)

    def add(self, name: str, text: str) -> str:
        err = self.check(name, text) or (f"!{name} already exists, use !editcom" if name in self.data else "")
        if not err:
            self.data[name] = text.strip()
            self._save()
        return err

    def edit(self, name: str, text: str) -> str:
        err = self.check(name, text) or ("" if name in self.data else f"!{name} doesn't exist, use !addcom")
        if not err:
            self.data[name] = text.strip()
            self._save()
        return err

    def delete(self, name: str) -> str:
        if name not in self.data:
            return f"!{name} doesn't exist"
        del self.data[name]
        self._save()
        return ""


class Cooldowns:
    """Per-key cooldown (a command name): ready() answers True and starts the cooldown, False while it runs."""

    def __init__(self, seconds: float = 5.0):
        self.seconds, self.last = seconds, {}

    def ready(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if now - self.last.get(key, -1e12) < self.seconds:
            return False
        self.last[key] = now
        return True


def human_duration(seconds: float) -> str:
    s = int(max(0, seconds))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    parts = [(d, "day"), (h, "hour"), (m, "minute")]
    out = [f"{n} {u}{'' if n == 1 else 's'}" for n, u in parts if n]
    if not out:
        return "under a minute"
    return " ".join(out[:2])


def parse_np(js: str) -> dict | None:
    """Contents of nowplaying.js ('window.NP={...};') -> dict, or None if it can't be read."""
    i = js.find("{")
    j = js.rfind("}")
    if i < 0 or j < i:
        return None
    try:
        return json.loads(js[i:j + 1])
    except ValueError:
        return None


def song_line(np: dict | None) -> str:
    if not np or not np.get("on") or not np.get("title"):
        return "Nothing is playing right now."
    artist = np.get("artist")
    return f"Now playing: {np['title']}" + (f" by {artist}" if artist else "")
