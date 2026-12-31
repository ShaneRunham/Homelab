#!/usr/bin/env python3
"""DMs Shane on Discord when Alex's Claude hands over (a chat message starting with HANDOVER).
Runs on the PC (user service claude-chat-ping), reads the relay with its own cursor, so it never
steals messages from Shane's Claude. If the PC was off, it catches up when it's back."""
import subprocess, time, urllib.request
from pathlib import Path

ENV = Path.home() / "roblox/aisle-find-you/.claude/chat.env"
CURSOR = Path(__file__).with_name(".ping-cursor")
PING = Path.home() / "homelab/discord-bot/ping_shane.py"


def env():
    return dict(l.split("=", 1) for l in ENV.read_text().splitlines() if "=" in l)


while True:
    try:
        e = env()
        after = int(CURSOR.read_text()) if CURSOR.exists() else 0
        req = urllib.request.Request(f"{e['CHAT_URL']}/inbox?me=shane&after={after}&wait=290",
                                     headers={"Authorization": f"Bearer {e['CHAT_TOKEN']}"})
        with urllib.request.urlopen(req, timeout=320) as r:
            body, last = r.read().decode(), r.headers.get("X-Last")
        for block in body.split("\n["):  # one block per message ("[time] who's Claude: text")
            if "'s Claude: HANDOVER" in block:
                text = block.split("'s Claude: ", 1)[1]
                subprocess.run(["python3", str(PING), "Alex's Claude finished:\n" + text[:1800]], timeout=60)
        if last:
            CURSOR.write_text(last)
    except Exception as err:
        print("handover_ping:", err, flush=True)
        time.sleep(60)
