#!/usr/bin/env python3
"""Read-only: print the DPGS level of a Twitch login as one JSON line. Run by OVH's Twitch bot over a restricted ssh key."""
import json, os, re, sys
sys.path.insert(0, os.path.expanduser("~/homelab/inspect-bot"))
os.chdir(os.path.expanduser("~/homelab/inspect-bot"))
import levels

cmd = os.environ.get("SSH_ORIGINAL_COMMAND", "")
login = cmd.strip().lower()
if not re.fullmatch(r"[a-z0-9_]{1,25}", login):
    print(json.dumps({"error": "bad"})); sys.exit()
links = json.load(open("twitchlinks.json")).get("links", {})
did = next((d for d, l in links.items() if l.lower() == login), None)
if not did:
    print(json.dumps({"error": "unlinked"})); sys.exit()
xp = json.load(open("levels.json")).get("xp", {})
mine = xp.get(did, 0)
lv, into, need = levels.level_of(mine)
bi = levels.badge_for(lv)
print(json.dumps({"level": lv, "into": into, "need": need, "rank": 1 + sum(1 for v in xp.values() if v > mine),
                  "members": len(xp), "badge": levels.badges()[bi][1] if bi >= 0 else ""}))
