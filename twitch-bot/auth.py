#!/usr/bin/env python3
"""One-time Twitch authorisation for the DPGS Twitch bot (PLAN.md, setup step 4).

    auth.py bot [expected_login]      run while logged in to the BOT account in the browser (default expected: dpgs_bot)
    auth.py broadcaster [login]       run while logged in to Shane's channel account (default: shanerunhamofficial)

Prints a link, listens on 127.0.0.1:3000 for Twitch's redirect (http://localhost:3000 must be in the Twitch app's OAuth
Redirect URLs), swaps the code for tokens and saves them in tokens.json (mode 600). Tokens are never printed.
The app's client id/secret are read at run time from TWITCH_ENV (default ~/homelab/inspect-bot/.env), never copied."""
import http.server
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV = Path(os.environ.get("TWITCH_ENV", Path.home() / "homelab/inspect-bot/.env"))
TOKENS = HERE / "tokens.json"
REDIRECT = "http://localhost:3000/"   # Twitch stores it with the trailing slash; must match exactly
ROLES = {
    "bot": ("chat:read chat:edit", "dpgs_bot"),
    "broadcaster": ("moderator:read:followers channel:read:subscriptions channel:moderate moderator:manage:automod_settings moderator:manage:blocked_terms moderator:manage:chat_settings moderator:manage:chat_messages moderator:manage:banned_users", "shanerunhamofficial"),
}


def client() -> tuple[str, str]:
    v = dict(l.split("=", 1) for l in ENV.read_text().splitlines() if "=" in l and not l.lstrip().startswith("#"))
    return v["TWITCH_CLIENT_ID"].strip(), v["TWITCH_CLIENT_SECRET"].strip()


def auth_url(client_id: str, scope: str, state: str) -> str:
    q = urllib.parse.urlencode({"client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
                                "scope": scope, "state": state, "force_verify": "true"})
    return "https://id.twitch.tv/oauth2/authorize?" + q


def post(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode())
    return json.load(urllib.request.urlopen(req, timeout=20))


def save(role: str, tok: dict, who: dict) -> None:
    store = json.loads(TOKENS.read_text()) if TOKENS.exists() else {}
    store[role] = {"access": tok["access_token"], "refresh": tok["refresh_token"], "login": who["login"],
                   "user_id": who["user_id"], "scopes": who.get("scopes", []),
                   "expires_at": int(time.time()) + int(tok.get("expires_in", 0))}
    tmp = TOKENS.with_suffix(".tmp")
    tmp.write_text(json.dumps(store))
    os.chmod(tmp, 0o600)
    tmp.replace(TOKENS)


def main() -> int:
    role = sys.argv[1] if len(sys.argv) > 1 else ""
    if role not in ROLES:
        print(__doc__)
        return 2
    scope, default = ROLES[role]
    expected = (sys.argv[2] if len(sys.argv) > 2 else default).lower()
    cid, secret = client()
    state = secrets.token_urlsafe(16)
    result: dict = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, text):
            body = f"<!doctype html><meta charset=utf-8><title>DPGS bot</title><body style='font:20px sans-serif;padding:40px'>{text}".encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in q and "error" not in q:
                return self.reply(404, "Nothing here.")
            if q.get("state", [""])[0] != state:
                return self.reply(400, "State mismatch, start again.")
            if "error" in q:
                result["error"] = q.get("error_description", q["error"])[0]
                return self.reply(400, "Twitch said no: " + result["error"])
            try:
                tok = post("https://id.twitch.tv/oauth2/token", {"client_id": cid, "client_secret": secret, "code": q["code"][0],
                                                                 "grant_type": "authorization_code", "redirect_uri": REDIRECT})
                req = urllib.request.Request("https://id.twitch.tv/oauth2/validate", headers={"Authorization": "OAuth " + tok["access_token"]})
                who = json.load(urllib.request.urlopen(req, timeout=20))
            except urllib.error.HTTPError as e:
                result["error"] = f"token exchange failed: HTTP {e.code}"
                return self.reply(500, result["error"])
            if who["login"].lower() != expected:
                result["error"] = f"logged in as {who['login']}, expected {expected}: nothing saved. Log in to the right account and rerun."
                return self.reply(400, result["error"])
            save(role, tok, who)
            result["ok"] = who["login"]
            self.reply(200, f"Done: {who['login']} authorised. You can close this tab.")

    srv = http.server.HTTPServer(("127.0.0.1", 3000), H)
    srv.timeout = 1
    print(f"Open this link while logged in as {expected}:\n{auth_url(cid, scope, state)}\n(waiting up to 10 minutes)", flush=True)
    end = time.time() + 600
    while time.time() < end and not result:
        srv.handle_request()
    srv.server_close()
    print("RESULT:", result.get("ok") and f"saved {role} token for {result['ok']}" or result.get("error", "timed out"))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
