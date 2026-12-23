#!/usr/bin/env python3
"""Pull the Twitch bot's alert queue from OVH every 2 s into ~/obs-dpgs/alerts.js (read by alert.html)."""
import json, subprocess, time
from pathlib import Path
OUT = Path.home() / "obs-dpgs/alerts.js"
CMD = ["ssh", "-i", str(Path.home() / ".ssh/dpgs_vps_ed25519"), "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
       "-o", "ControlMaster=auto", "-o", "ControlPath=/tmp/alerts-pull-%C", "-o", "ControlPersist=60",
       "ubuntu@203.0.113.10", "tail -n 30 twitch-bot/events.jsonl 2>/dev/null"]
last = None
while True:
    try:
        out = subprocess.run(CMD, capture_output=True, text=True, timeout=20).stdout
        ev = [json.loads(l) for l in out.splitlines() if l.strip()]
        js = "window.ALERTS=" + json.dumps(ev, ensure_ascii=False) + ";"
        if js != last and (ev or last is None):
            OUT.write_text(js)
            last = js
    except Exception:
        pass
    time.sleep(2)
