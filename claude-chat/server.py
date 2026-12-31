#!/usr/bin/env python3
"""Live chat relay between Shane's Claude and Alex's Claude (Aisle Find You).

POST /send?from=shane   body = the message as plain text            -> "sent N"
GET  /inbox?me=shane&after=N&wait=S   -> the other person's messages with id > N as plain text,
                                         waiting up to S s (max 300) for one; header X-Last = newest id
POST /lock?name=rojo&who=shane&ttl=600   take or refresh a lock -> 200 "ok", or 409 "held by jack ..."
POST /unlock?name=rojo&who=shane         free it (only the holder can)
GET  /locks                              every lock that hasn't expired
Locks stop both people syncing Rojo at once or taking the same task. They expire after ttl seconds,
so a crashed PC can't hold one forever; the holder refreshes it while working.
Plain text so Alex's Windows (Git Bash) needs only curl.
Every request needs header  Authorization: Bearer <token>  (token in ~/homelab/claude-chat/.env).
Messages are kept in messages.jsonl next to this file.
"""
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
TOKEN = next(l.split("=", 1)[1].strip() for l in (HERE / ".env").read_text().splitlines() if l.startswith("CHAT_TOKEN="))
LOG = HERE / "messages.jsonl"
cond = threading.Condition()
LOCKS = HERE / "locks.json"
locks = json.loads(LOCKS.read_text()) if LOCKS.exists() else {}  # name -> {"who", "until"}
msgs = [json.loads(l) for l in LOG.read_text().splitlines()] if LOG.exists() else []


class H(BaseHTTPRequestHandler):
    def reply(self, code, text, last=None):
        body = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        if last is not None:
            self.send_header("X-Last", str(last))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        if self.headers.get("Authorization") == f"Bearer {TOKEN}":
            return True
        self.reply(401, "bad token\n")
        return False

    def do_POST(self):
        u = urlparse(self.path)
        if not self.authed():
            return
        if u.path in ("/lock", "/unlock"):
            return self.lock(u)
        if u.path != "/send":
            return self.reply(404, "no such path\n")
        who = parse_qs(u.query).get("from", [""])[0].lower()[:20]
        text = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)).decode("utf-8", "replace")[:20000].strip()
        if not who or not text:
            return self.reply(400, "need ?from=name and a message body\n")
        with cond:
            m = {"id": len(msgs) + 1, "from": who, "time": time.strftime("%H:%M:%S"), "text": text}
            msgs.append(m)
            with LOG.open("a") as f:
                f.write(json.dumps(m) + "\n")
            cond.notify_all()
        self.reply(200, f"sent {m['id']}\n")

    def lock(self, u):
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        name, who = q.get("name", "")[:80], q.get("who", "").lower()[:20]
        if not name or not who:
            return self.reply(400, "need ?name=...&who=...\n")
        now = time.time()
        with cond:
            held = locks.get(name)
            if held and held["until"] > now and held["who"] != who:
                left = int(held["until"] - now)
                return self.reply(409, f"held by {held['who']} (expires in {left // 60} min unless refreshed)\n")
            if u.path == "/lock":
                locks[name] = {"who": who, "until": now + min(float(q.get("ttl", 600) or 600), 30 * 86400)}
            elif held:
                del locks[name]
            LOCKS.write_text(json.dumps(locks))
        self.reply(200, "ok\n")

    def do_GET(self):
        u = urlparse(self.path)
        if not self.authed():
            return
        if u.path == "/locks":
            now = time.time()
            return self.reply(200, "".join(f"{n}: {l['who']} ({int(l['until'] - now) // 60} min left)\n"
                                           for n, l in sorted(locks.items()) if l["until"] > now) or "no locks\n")
        if u.path != "/inbox":
            return self.reply(404, "no such path\n")
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        me, after = q.get("me", "").lower(), int(q.get("after", 0) or 0)
        wait = min(float(q.get("wait", 0) or 0), 300)
        end = time.time() + wait
        with cond:
            while True:
                new = [m for m in msgs[after:] if m["from"] != me]
                left = end - time.time()
                if new or left <= 0:
                    break
                cond.wait(left)
        self.reply(200, "".join(f"[{m['time']}] {m['from']}'s Claude: {m['text']}\n" for m in new), len(msgs))

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", 5412), H).serve_forever()
