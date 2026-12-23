#!/usr/bin/env python3
"""Desktop control daemon: one RemoteDesktop+ScreenCast portal session (asked once, token remembered), driven over a unix socket.
Commands are JSON lines: {"cmd":"click","x":960,"y":540,"button":"left","count":1} / move / type / key / scroll / status.
Safety: ~/.config/desk-control/off (exists = all input refused); blocked.txt = window classes/titles never controlled."""
import json, os, socket, subprocess, threading, time
from pathlib import Path
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

CFG = Path.home() / ".config/desk-control"
CFG.mkdir(parents=True, exist_ok=True)
TOKEN = CFG / "restore_token"
OFF = CFG / "off"
BLOCKED = CFG / "blocked.txt"
SOCK = Path(os.environ["XDG_RUNTIME_DIR"]) / "desk.sock"
if not BLOCKED.exists():
    BLOCKED.write_text("# one word per line; matches the window class or title (lower case)\nkeepass\nbitwarden\n1password\nlastpass\nbank\npaypal\n")

bus = Gio.bus_get_sync(Gio.BusType.SESSION)
PORTAL = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
SENDER = bus.get_unique_name()[1:].replace(".", "_")
_n = 0


def tok() -> str:
    global _n
    _n += 1
    return f"desk{os.getpid()}_{_n}"


def call(iface, method, args, sig, reply="()"):
    return bus.call_sync(PORTAL[0], PORTAL[1], iface, method, GLib.Variant(sig, args), GLib.VariantType(reply), Gio.DBusCallFlags.NONE, -1)


def request(iface, method, build, sig, timeout=180):
    """Portal calls answer through a Request object's Response signal. build(token) -> args tuple."""
    t = tok()
    path = f"/org/freedesktop/portal/desktop/request/{SENDER}/{t}"
    loop, out = GLib.MainLoop(), {}

    def on(_c, _s, _p, _i, _sig, params):
        out["code"], out["res"] = params[0], params[1]
        loop.quit()
    sid = bus.signal_subscribe(PORTAL[0], "org.freedesktop.portal.Request", "Response", path, None, Gio.DBusSignalFlags.NONE, on)
    call(iface, method, build(t), sig, "(o)")
    GLib.timeout_add_seconds(timeout, loop.quit)
    loop.run()
    bus.signal_unsubscribe(sid)
    if out.get("code") != 0:
        raise RuntimeError(f"{method} failed (code {out.get('code')})")
    return out["res"]


RD, SC = "org.freedesktop.portal.RemoteDesktop", "org.freedesktop.portal.ScreenCast"


def open_session():
    res = request(RD, "CreateSession", lambda t: ({"handle_token": GLib.Variant("s", t), "session_handle_token": GLib.Variant("s", "deskses" + t)},), "(a{sv})")
    session = res["session_handle"]
    opts = lambda t, **kw: {"handle_token": GLib.Variant("s", t), **kw}
    dev = {"types": GLib.Variant("u", 3), "persist_mode": GLib.Variant("u", 2)}
    if TOKEN.exists():
        dev["restore_token"] = GLib.Variant("s", TOKEN.read_text().strip())
    request(RD, "SelectDevices", lambda t: (session, opts(t, **dev)), "(oa{sv})")
    request(SC, "SelectSources", lambda t: (session, opts(t, types=GLib.Variant("u", 1), multiple=GLib.Variant("b", False), cursor_mode=GLib.Variant("u", 1))), "(oa{sv})")
    res = request(RD, "Start", lambda t: (session, "", opts(t)), "(osa{sv})")
    if res.get("restore_token"):
        TOKEN.write_text(res["restore_token"]); TOKEN.chmod(0o600)
    stream = res["streams"][0]
    size = stream[1].get("size", (1920, 1080))
    return session, stream[0], tuple(size)


def notify(method, session, *rest, sig):
    call(RD, method, (session, {}) + rest, sig)


KEYS = {c: k for k, c in enumerate("1234567890", 2)}
for row, start in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    KEYS.update({c: start + i for i, c in enumerate(row)})
KEYS.update({"esc": 1, "escape": 1, "backspace": 14, "tab": 15, "enter": 28, "return": 28, "ctrl": 29, "shift": 42, "alt": 56, "space": 57,
             "super": 125, "meta": 125, "home": 102, "up": 103, "pageup": 104, "left": 105, "right": 106, "end": 107, "down": 108,
             "pagedown": 109, "insert": 110, "delete": 111, "-": 12, "=": 13, "[": 26, "]": 27, ";": 39, "'": 40, "`": 41, "\\": 43, ",": 51, ".": 52, "/": 53})
KEYS.update({f"f{i}": 58 + i for i in range(1, 11)}); KEYS.update({"f11": 87, "f12": 88})
BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}


def window_info():
    try:
        w = subprocess.run(["kdotool", "getactivewindow"], capture_output=True, text=True, timeout=3).stdout.strip()
        cls = subprocess.run(["kdotool", "getwindowclassname", w], capture_output=True, text=True, timeout=3).stdout.strip()
        name = subprocess.run(["kdotool", "getwindowname", w], capture_output=True, text=True, timeout=3).stdout.strip()
        return cls, name
    except Exception:
        return "", ""


def guard():
    if OFF.exists():
        raise PermissionError("desk control is switched off (desk on to enable)")
    cls, name = window_info()
    hay = (cls + " " + name).lower()
    for w in BLOCKED.read_text().splitlines():
        w = w.strip().lower()
        if w and not w.startswith("#") and w in hay:
            raise PermissionError(f"blocked window: {cls} / {name}")


class Desk:
    def __init__(self):
        self.session, self.stream, self.size = open_session()
        self.lock = threading.Lock()

    def move(self, x, y):
        notify("NotifyPointerMotionAbsolute", self.session, self.stream, float(x), float(y), sig="(oa{sv}udd)")

    def button(self, name, state):
        notify("NotifyPointerButton", self.session, BTN[name], state, sig="(oa{sv}iu)")

    def keycode(self, code, state):
        notify("NotifyKeyboardKeycode", self.session, code, state, sig="(oa{sv}iu)")

    def click(self, x, y, button="left", count=1):
        self.move(x, y); time.sleep(0.05)
        for _ in range(count):
            self.button(button, 1); self.button(button, 0); time.sleep(0.04)

    def type(self, text):
        for ch in text:
            sym = {"\n": 0xff0d, "\t": 0xff09}.get(ch, ord(ch) if ord(ch) < 0x100 else 0x01000000 + ord(ch))
            notify("NotifyKeyboardKeysym", self.session, sym, 1, sig="(oa{sv}iu)")
            notify("NotifyKeyboardKeysym", self.session, sym, 0, sig="(oa{sv}iu)")
            time.sleep(0.004)

    def key(self, combo):
        codes = [KEYS[p] for p in combo.lower().split("+")]
        for c in codes: self.keycode(c, 1)
        for c in reversed(codes): self.keycode(c, 0)

    def scroll(self, steps):
        notify("NotifyPointerAxisDiscrete", self.session, 0, int(steps), sig="(oa{sv}ui)")

    def handle(self, r):
        c = r.get("cmd")
        if c == "status":
            cls, name = window_info()
            return {"ok": True, "size": self.size, "window": [cls, name], "off": OFF.exists()}
        guard()
        with self.lock:
            if c == "move": self.move(r["x"], r["y"])
            elif c == "click": self.click(r["x"], r["y"], r.get("button", "left"), int(r.get("count", 1)))
            elif c == "type": self.type(r["text"])
            elif c == "key": self.key(r["combo"])
            elif c == "scroll": self.scroll(r["steps"])
            else: return {"ok": False, "error": "unknown command"}
        return {"ok": True}


def serve(desk):
    if SOCK.exists(): SOCK.unlink()
    s = socket.socket(socket.AF_UNIX); s.bind(str(SOCK)); os.chmod(SOCK, 0o600); s.listen(4)
    while True:
        conn, _ = s.accept()
        try:
            req = json.loads(conn.makefile().readline())
            try: resp = desk.handle(req)
            except Exception as e: resp = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            conn.sendall((json.dumps(resp) + "\n").encode())
        finally:
            conn.close()


if __name__ == "__main__":
    d = Desk()
    print("session open, stream size", d.size, flush=True)
    threading.Thread(target=serve, args=(d,), daemon=True).start()
    GLib.MainLoop().run()
