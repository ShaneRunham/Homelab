"""Puts today's Claude Code usage on the VS Code Discord card (vscord's second line), e.g.
"Claude today: 48 prompts · 214M tokens". Tokens = everything incl. cache reads (Shane's pick, 18 Dec).
Reads ~/.claude/projects/*/*.jsonl, writes ~/.config/Code/User/settings.json only when the text changes
(vscord picks up settings changes live). Run by claude-presence.timer every 2 min."""
import datetime as d, glob, json, os
from pathlib import Path

SETTINGS = Path.home() / ".config/Code/User/settings.json"
KEYS = ["vscord.status.state.text.idle", "vscord.status.state.text.notInFile",
        "vscord.status.state.text.editing", "vscord.status.state.text.viewing"]


def is_prompt(e):
    if e.get("type") != "user" or e.get("isMeta") or e.get("isSidechain") or e.get("isCompactSummary"):
        return False
    c = (e.get("message") or {}).get("content")
    if isinstance(c, str):
        return not c.lstrip().startswith("<")
    if isinstance(c, list):   # VS Code sends a list; tool results are lists too, so need a real text block
        return any(b.get("type") == "text" and not b.get("text", "").lstrip().startswith("<") for b in c
                   if isinstance(b, dict)) and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c)
    return False


def today_usage():
    today = d.datetime.now().astimezone().date()
    prompts, tokens, seen = 0, 0, set()
    for f in glob.glob(str(Path.home() / ".claude/projects/*/*.jsonl")):
        if d.date.fromtimestamp(os.path.getmtime(f)) < today:
            continue
        for line in open(f, errors="ignore"):
            if '"timestamp"' not in line:
                continue
            try:
                e = json.loads(line)
                if d.datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00")).astimezone().date() != today:
                    continue
            except (ValueError, KeyError, TypeError):
                continue
            if is_prompt(e):
                prompts += 1
            m = e.get("message") or {}
            if e.get("type") == "assistant" and m.get("usage") and m.get("id") not in seen:
                seen.add(m.get("id"))
                u = m["usage"]
                tokens += sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens",
                                                      "cache_read_input_tokens", "cache_creation_input_tokens"))
    return prompts, tokens


def short(n):
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + unit
    return str(n)


prompts, tokens = today_usage()
text = f"Claude today: {prompts} prompt{'s' * (prompts != 1)} · {short(tokens)} tokens"
cfg = json.loads(SETTINGS.read_text())
if any(cfg.get(k) != text for k in KEYS):
    cfg.update({k: text for k in KEYS})
    tmp = SETTINGS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=4))
    os.replace(tmp, SETTINGS)
print(text)
