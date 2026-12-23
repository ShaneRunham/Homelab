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


def song_line(np: dict | None, now_ms: float | None = None, max_age: float = 30.0) -> str:
    """np['ts'] is ms since the epoch; data older than max_age seconds means the PC stopped pushing (off/asleep)."""
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    stale = np is not None and np.get("ts") is not None and (now_ms - np["ts"]) / 1000 > max_age
    if not np or not np.get("on") or not np.get("title") or stale:
        return "🎵 Nothing is playing right now."
    artist = np.get("artist")
    return f"🎵 Now playing: {np['title']}" + (f" by {artist}" if artist else "")


# ---------------------------------------------------------------- !help
# name -> (one-line description, mod only). The single source for !help; bot.py registers handlers for the same names.
BUILTINS = {
    "help": ("lists the commands; !help <command> explains one", False),
    "commands": ("same as !help", False),
    "uptime": ("how long the stream has been live", False),
    "followage": ("how long you've followed the channel", False),
    "song": ("what's playing right now", False),
    "rank": ("your DPGS level and badge (link first with /stream link in the DPGS Discord)", False),
    "sr": ("request a song from the streamer's library: !sr <song or artist>", False),
    "skip": ("skip the current song", True),
    "srmode": ("song requests: !srmode approve|auto|off", True),
    "requests": ("list requests waiting for approval", True),
    "approve": ("play a waiting request: !approve [number|all]", True),
    "reject": ("remove a waiting request: !reject [number|all]", True),
    "addcom": ("add a command: !addcom <name> <text>", True),
    "editcom": ("change a command: !editcom <name> <text>", True),
    "delcom": ("remove a command: !delcom <name>", True),
    "shoutout": ("plug another streamer with a link: !shoutout <name>", True),
    "purge": ("clear all of chat, or one person's messages: !purge [name] (mods)", True),
    "roll": ("roll a die: !roll, !roll 20 (any size up to 1000)", False),
    "8ball": ("ask the magic 8-ball: !8ball <question>", False),
    "game": ("what the streamer is playing", False),
    "testalert": ("show a test alert on stream: !testalert follow|sub|raid|gift [name] (streamer only)", True),
}
HELP_MAX = 380      # one chat message (Twitch allows 500); leave room for the @name


def help_line(available: set, customs, mods: bool = False, limit: int = HELP_MAX) -> str:
    """The !help reply. `available` = built-in names that are switched on; customs = custom command names.
    Viewers see public commands; `mods=True` lists the mod commands instead. Always one line, capped at `limit`."""
    names = [n for n, (_, mod_only) in BUILTINS.items() if n in available and mod_only == mods and n != "commands"]
    if not mods:
        names = [n for n in names if n != "help"] + sorted(c for c in customs if c not in BUILTINS)
    head = "🛡️ Mod commands: " if mods else "📋 Commands: "
    tail = " • !help <command> for details" if not mods else ""
    shown = []
    for i, n in enumerate(names):
        more = len(names) - i - 1
        suffix = f" (+{more} more)" if more else ""
        if len(head) + len(" • ".join("!" + x for x in shown + [n])) + len(suffix) + len(tail) > limit:
            return head + " • ".join("!" + x for x in shown) + f" (+{len(names) - len(shown)} more)" + tail
        shown.append(n)
    return head + " • ".join("!" + x for x in shown) + tail if shown else head.rstrip(": ") + ": none"


def help_for(name: str, customs: dict | None = None) -> str:
    """!help <command>: one line about a single command."""
    name = name.lower().lstrip("!")
    if name in BUILTINS:
        desc, mod_only = BUILTINS[name]
        return f"!{name}: {desc}" + (" (mods only)" if mod_only else "")
    if customs and name in customs:
        return f"!{name}: {customs[name]}"
    return f"I don't know !{name}. Type !help for the list."


# ---------------------------------------------------------------- step 4: stream alerts (EventSub)
def alert_from_event(sub_type: str, e: dict) -> dict | None:
    """EventSub notification -> {'type': follow|sub|raid|gift, 'name', 'extra'} for the overlay, or None to ignore it."""
    if sub_type == "channel.follow":
        return {"type": "follow", "name": e.get("user_name", ""), "extra": ""}
    if sub_type == "channel.subscribe":
        if e.get("is_gift"):
            return None            # the gifter's own event covers it
        return {"type": "sub", "name": e.get("user_name", ""), "extra": ""}
    if sub_type == "channel.subscription.message":
        m = e.get("cumulative_months")
        return {"type": "sub", "name": e.get("user_name", ""), "extra": f"{m} months" if m and m > 1 else ""}
    if sub_type == "channel.subscription.gift":
        n = e.get("total", 1)
        who = "Anonymous" if e.get("is_anonymous") else e.get("user_name", "")
        return {"type": "gift", "name": who, "extra": f"{n} sub{'' if n == 1 else 's'}"}
    if sub_type == "channel.raid":
        v = e.get("viewers", 0)
        return {"type": "raid", "name": e.get("from_broadcaster_user_name", ""), "extra": f"{v} viewer{'' if v == 1 else 's'}"}
    return None


# ---------------------------------------------------------------- fun commands
EIGHTBALL = ["It is certain.", "Without a doubt.", "Yes, definitely.", "Most likely.", "Signs point to yes.",
             "Ask again later.", "Cannot predict now.", "Better not tell you now.",
             "Don't count on it.", "My sources say no.", "Very doubtful.", "Outlook not so good."]
LOGIN_RE = re.compile(r"^[a-z0-9_]{1,25}$")


def parse_roll(args: list[str]) -> int | None:
    """!roll -> 6 sides; !roll 20 / !roll d20 -> 20; None if it isn't a number from 2 to 1000."""
    if not args:
        return 6
    a = args[0].lower().lstrip("d")
    return int(a) if a.isdigit() and 2 <= int(a) <= 1000 else None
