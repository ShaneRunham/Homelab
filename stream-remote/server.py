#!/usr/bin/env python3
"""Stream Remote: Shane plays the PS5 on the TV and runs the whole stream from the tablet. https://fedora.tailnet.ts.net:8451
Opens the PS5 window + OBS, goes live, switches scenes, replay, sound, music, Twitch title/category, ends the stream.
Listens on 127.0.0.1 only; `tailscale serve` publishes it to the tailnet. Twitch uses its own token (scope
channel:manage:broadcast, approved from the phone, kept in ~/.config/stream-remote/), separate from the chat bot's on OVH."""
import asyncio, base64, collections, contextlib, importlib.util, itertools, json, os, random, re, signal, struct, subprocess, time
from pathlib import Path

import aiohttp
from aiohttp import web

HOME, HERE = Path.home(), Path(__file__).resolve().parent
PORT, HOSTS = 5410, {"fedora.tailnet.ts.net:8451", "127.0.0.1:5410"}
CHANNEL = "shanerunhamofficial"
SCOPES = "channel:manage:broadcast user:write:chat"
GAME_JS = HOME / "obs-dpgs/game.js"
TOKEN = HOME / ".config/stream-remote/twitch.json"
BOT_ENV = HOME / "homelab/inspect-bot/.env"
SCENES = ["Starting Soon", "Roblox", "GTA VI", "Info Rail", "Chill", "BRB", "Ending"]


def load_check():
    sp = importlib.util.spec_from_file_location("stream_check", HOME / "obs-dpgs/tools/stream-check.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


SC = load_check()     # helpers + the OBS client
SC.METERS = 0         # this connection stays open and is mostly idle: no 20-a-second sound levels
CHECK = load_check()  # the Stream Check itself, which does need them


ART = {p.name for p in (HERE / "art").glob("*.webp")}


class Oops(Exception):
    """A plain-words message for the phone."""


# ---------- OBS ----------
class Obs:
    def __init__(self):
        self.lock, self.o = asyncio.Lock(), None

    async def req(self, t, **d):
        async with self.lock:
            for fresh in (False, True):   # an idle connection may have died with OBS: one retry on a new one
                try:
                    if fresh or self.o is None:
                        await self.drop()
                        o = SC.OBS()
                        await o.connect(HTTP)
                        self.o = o
                    return await self.o.req(t, **d)
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, TypeError, KeyError, ValueError):
                    await self.drop()
                    if fresh or t in ("StartStream", "StopStream"):   # never send these twice
                        raise Oops("OBS isn't answering.")

    async def drop(self):
        if self.o:
            try:
                await self.o.ws.close()
            except Exception:
                pass
        self.o = None


OBS, HTTP = Obs(), None
last_bytes, cache, opening = (0, 0), {}, None   # opening = the task behind "Get everything ready"


async def cached(key, secs, fn):
    if key not in cache or time.monotonic() - cache[key][0] > secs:
        cache[key] = (time.monotonic(), await fn())
    return cache[key][1]


def game():
    m = re.search(r"GAME\s*=\s*(\".*\")", GAME_JS.read_text())
    return json.loads(m[1]) if m else ""


async def ps5_window():
    """The PS5 window's id. kdotool misses an open window about 1 time in 20, so a miss is asked again."""
    for _ in range(3):
        if w := await SC.chiaki_window():
            return w


async def connected():
    """chiaki-ng opens its sound only once the PS5 is really streaming; its window appears before that (a loading circle)."""
    return 'application.name = "chiaki-ng"' in (await SC.sh("pactl", "list", "sink-inputs"))[1]


async def picture(window):
    """True when OBS shows the PS5 window that is open now (same test as Stream Check) and the PS5 is streaming to it."""
    if not window or not await connected():
        return False
    try:
        on = json.loads(SC.KEEPER.read_text())["window"]
    except (OSError, ValueError, KeyError):
        return False
    item = await OBS.req("GetSceneItemId", sceneName="Roblox", sourceName="Game Capture")
    tr = item and await OBS.req("GetSceneItemTransform", sceneName="Roblox", sceneItemId=item["sceneItemId"])
    return bool(tr and tr["sceneItemTransform"]["sourceWidth"]) and on == window


async def status():
    global last_bytes
    window, ps5 = await asyncio.gather(cached("window", 4, ps5_window), cached("ps5", 8, lambda: asyncio.to_thread(SC.ps5_state)))
    s = {"ps5": ps5 == "200", "window": bool(window), "obs": False, "picture": False, "live": False, "game": game(),
         "opening": bool(opening and not opening.done()), "twitch": await cached("twitch", 30, twitch_info), "apps": await cached("apps", 4, apps_open)}
    try:
        st, sc = await OBS.req("GetStreamStatus"), await OBS.req("GetCurrentProgramScene")
        s.update(obs=True, live=st["outputActive"], reconnecting=st["outputReconnecting"], secs=st["outputDuration"] // 1000,
                 scene=sc["currentProgramSceneName"], skipped=st["outputSkippedFrames"], frames=st["outputTotalFrames"],
                 picture=await cached("picture", 4, lambda: picture(window)), sound={})
        now, (t0, b0) = time.monotonic(), last_bytes
        if now - t0 > 1.5:
            s["kbps"] = round((st["outputBytes"] - b0) * 8 / 1000 / (now - t0)) if st["outputBytes"] >= b0 and now - t0 < 20 else None
            last_bytes, cache["kbps"] = (now, st["outputBytes"]), (now, s["kbps"])
        else:
            s["kbps"] = cache.get("kbps", (0, None))[1]
        for n in ("Game", "Music"):
            v, m = await OBS.req("GetInputVolume", inputName=n), await OBS.req("GetInputMute", inputName=n)
            if v and m:
                s["sound"][n] = {"level": round(v["inputVolumeMul"] ** (1 / 3) * 100), "muted": m["inputMuted"]}
    except (Oops, TypeError, KeyError):
        pass
    return s


# ---------- Twitch ----------
def client():
    v = dict(l.split("=", 1) for l in BOT_ENV.read_text().splitlines() if "=" in l and not l.lstrip().startswith("#"))
    return v["TWITCH_CLIENT_ID"].strip(), v["TWITCH_CLIENT_SECRET"].strip()


def save_token(t, uid):
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    tmp = TOKEN.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump({"access": t["access_token"], "refresh": t["refresh_token"], "user_id": uid, "until": time.time() + t["expires_in"], "scope": t.get("scope", [])}, f)
    tmp.replace(TOKEN)


tw_lock = asyncio.Lock()


async def access():
    async with tw_lock:
        t = json.loads(TOKEN.read_text())
        if t["until"] - time.time() < 600:
            cid, sec = client()
            async with HTTP.post("https://id.twitch.tv/oauth2/token", data={"client_id": cid, "client_secret": sec,
                                 "grant_type": "refresh_token", "refresh_token": t["refresh"]}) as r:
                if r.status in (400, 401):
                    TOKEN.unlink()    # access was removed on Twitch: the page shows Connect again
                    raise Oops("Twitch needs connecting again.")
                if r.status != 200:
                    raise Oops("Twitch isn't answering. Try again.")
                save_token(await r.json(), t["user_id"])
            t = json.loads(TOKEN.read_text())
        return t["access"], t["user_id"]


async def helix(method, path, body=None, **params):
    tok, _ = await access()
    try:
        async with HTTP.request(method, "https://api.twitch.tv/helix/" + path, params=params, json=body,
                                headers={"Client-Id": client()[0], "Authorization": f"Bearer {tok}"}) as r:
            if r.status == 204:
                return []
            data = await r.json()
            if r.status != 200:
                raise Oops("Twitch said no: " + str(data.get("message", r.status))[:120])
            return data["data"]
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise Oops("Twitch isn't answering. Try again.")


async def twitch_info():
    if not TOKEN.exists():
        return {"connected": False}
    chat = "user:write:chat" in json.loads(TOKEN.read_text()).get("scope", [])   # connected before chat was added: ask once more
    try:
        uid = (await access())[1]
        ch, st = await asyncio.gather(helix("GET", "channels", broadcaster_id=uid), helix("GET", "streams", user_id=uid))
        return {"connected": True, "chat": chat, "title": ch[0]["title"], "category": ch[0]["game_name"], "viewers": st[0]["viewer_count"] if st else None}
    except (Oops, aiohttp.ClientError, asyncio.TimeoutError):
        return {"connected": TOKEN.exists(), "chat": chat, "error": True}


async def find_category(name):
    if name.lower() in ("gta vi", "gta 6", "gta6"):
        name = "Grand Theft Auto VI"
    hit = await helix("GET", "games", name=name)
    if not hit:
        hit = [g for g in await helix("GET", "search/categories", query=name, first=20) if g["name"].lower() == name.lower()]
    if not hit:
        raise Oops(f"Twitch has no category called “{name}”. For a Roblox game, use Roblox.")
    return hit[0]["id"]


async def connect_wait(dc, secs, every):
    """Polls until Shane presses Authorize on Twitch. Only his channel is accepted."""
    cid, sec = client()
    end = time.monotonic() + secs
    while time.monotonic() < end:
        await asyncio.sleep(every)
        try:
            async with HTTP.post("https://id.twitch.tv/oauth2/token", data={"client_id": cid, "client_secret": sec, "scopes": SCOPES,
                                 "device_code": dc, "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}) as r:
                if r.status != 200:
                    if "pending" in (await r.text()):
                        continue
                    connect["note"] = "Twitch didn't approve it. Press Connect to try again."
                    return
                t = await r.json()
            async with HTTP.get("https://id.twitch.tv/oauth2/validate", headers={"Authorization": "OAuth " + t["access_token"]}) as r:
                who = await r.json()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            continue
        if who.get("login") != CHANNEL:
            connect["note"] = f"That was the {who.get('login')} account. Log in to Twitch as {CHANNEL} and try again."
            return
        save_token(t, who["user_id"])
        cache.pop("twitch", None)
        return
    connect["note"] = "That link ran out. Press Connect to try again."


connect = {}


# ---------- chat ----------
CHAT = collections.deque(maxlen=80)   # {id, uid, name, color, parts: [text or {"e": emote id}]}


def chat_line(line):
    """One line from Twitch chat into CHAT. Returns what the open pages need: one message, or everything after a delete."""
    m = re.match(r"@(\S+) :(\S+) (PRIVMSG|CLEARMSG|CLEARCHAT) #\S+(?: :(.*))?$", line)
    if not m:
        return None
    tags, kind, text = dict(t.partition("=")[::2] for t in m[1].split(";")), m[3], m[4] or ""
    if kind != "PRIVMSG":     # a moderator removed a message, or banned someone, or cleared the chat
        key, val = ("id", tags.get("target-msg-id")) if kind == "CLEARMSG" else ("uid", tags.get("target-user-id"))
        keep = [x for x in CHAT if val and x[key] != val]
        CHAT.clear()
        CHAT.extend(keep)
        return {"all": keep}
    if text.startswith("\x01ACTION "):
        text = text[8:].rstrip("\x01")
    spots = sorted((int(a), int(b), e.split(":")[0]) for e in tags.get("emotes", "").split("/") if e for a, b in [r.split("-") for r in e.split(":")[1].split(",")])
    parts, at = [], 0
    for a, b, e in spots:
        parts += [text[at:a], {"e": e, "t": text[a:b + 1]}]
        at = b + 1
    CHAT.append({"id": tags.get("id"), "uid": tags.get("user-id"), "name": tags.get("display-name") or m[2].split("!")[0],
                 "color": tags.get("color", ""), "parts": [p for p in parts + [text[at:]] if p]})
    return {"add": CHAT[-1]}


async def tell_pages(msg):
    await asyncio.gather(*(asyncio.wait_for(ws.send_json(msg), 3) for ws in list(OPEN)), return_exceptions=True)


async def read_chat():
    """Reads the channel's public chat, no login needed. Always on, so the page has the last messages when it opens."""
    while True:
        try:
            async with HTTP.ws_connect("wss://irc-ws.chat.twitch.tv:443") as ws:
                for x in ("CAP REQ :twitch.tv/tags twitch.tv/commands", f"NICK justinfan{random.randint(10000, 89999)}", f"JOIN #{CHANNEL}"):
                    await ws.send_str(x)
                while (m := await ws.receive(timeout=600)).type == aiohttp.WSMsgType.TEXT:   # Twitch pings every 5 minutes
                    for line in m.data.split("\r\n"):
                        if line.startswith("PING"):
                            await ws.send_str("PONG :tmi.twitch.tv")
                        elif msg := chat_line(line):
                            await tell_pages(msg)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, IndexError) as e:
            print("chat:", type(e).__name__, flush=True)
        await asyncio.sleep(5)


# ---------- actions ----------
async def a_say(d):
    text = " ".join(str(d.get("text", "")).split())
    if not text or len(text) > 500:
        raise Oops("Type something first." if not text else "Twitch messages stop at 500 letters.")
    uid = (await access())[1]
    r = (await helix("POST", "chat/messages", {"broadcaster_id": uid, "sender_id": uid, "message": text}))[0]
    if not r["is_sent"]:
        raise Oops("Twitch didn't post that: " + str((r.get("drop_reason") or {}).get("message", "no reason given"))[:120])


def launch():
    # its own scope, so restarting this service never closes OBS
    subprocess.Popen(["systemd-run", "--user", "--scope", "--collect", "--quiet", str(HOME / ".local/bin/stream-start"), "--no-ask"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


async def get_ready():
    """A PS5 that has just been switched on refuses the first connection and chiaki-ng closes: start it again, up to 4 goes."""
    connect["note2"] = ""
    for go in range(4):
        launch()
        await asyncio.sleep(8)
        for _ in range(35):
            if await connected():
                for _ in range(40):    # OBS may still be opening; then it picks the PS5 window up on its own (capture-keeper)
                    try:
                        if await picture(await ps5_window()):
                            return
                    except Oops:
                        pass
                    await asyncio.sleep(1.5)
                connect["note2"] = "The PS5 is connected but OBS can't see it. Wait a moment, then tap Check."
                return
            if (await SC.sh("pgrep", "-x", "chiaki"))[0] != 0:
                break
            await asyncio.sleep(2)
        print("PS5 didn't connect, try", go + 1, flush=True)
        await asyncio.sleep(4)
    connect["note2"] = "The PS5 won't connect. Restart the PS5, then try again."


async def a_open(d):
    global opening
    if opening and not opening.done():
        return
    if await asyncio.to_thread(SC.ps5_state) != "200":
        raise Oops("Turn the PS5 on first. If you just did, give it 30 seconds.")
    opening = asyncio.create_task(get_ready())


APPS = {"the PS5 window": ("-x", "chiaki"), "OBS": ("-x", "obs"), "Apple Music": ("-f", rf"^/opt/brave\.com/brave/brave --user-data-dir={HOME}/\.config/brave-music ")}


async def pids(app):
    return [int(p) for p in (await SC.sh("pgrep", *APPS[app]))[1].split()]


async def apps_open():
    return [a for a in APPS if await pids(a)]


async def a_close(d):
    """Closes what Get everything ready opens. Never while live or recording, nor when OBS can't say whether it is."""
    if busy.get("live") and busy["live"].locked():
        raise Oops("It's going live. End the stream first.")
    if await pids("OBS"):
        try:
            live, rec = (await OBS.req("GetStreamStatus"))["outputActive"], (await OBS.req("GetRecordStatus"))["outputActive"]
        except (Oops, TypeError):
            raise Oops("OBS isn't answering yet. Wait 10 seconds and try again.")
        if live or rec:
            raise Oops("You're live. End the stream first." if live else "OBS is recording. Stop that on the PC first.")
    if opening and not opening.done():
        opening.cancel()
    await SC.sh("pkill", "-f", f"^/bin/bash {HOME}/.local/bin/stream-start")   # it may still be waiting to open OBS
    if await pids("OBS"):
        await OBS.req("StopReplayBuffer")   # else OBS asks "are you sure?" on the PC
        await OBS.drop()
    for _ in range(2):   # twice: Apple Music may have been just about to open
        for a in APPS:
            for p in await pids(a):
                with contextlib.suppress(ProcessLookupError):
                    # asked to close, so they save first; chiaki-ng would answer with a "put the PS5 to sleep?" box on the PC and stay open
                    os.kill(p, signal.SIGKILL if a == "the PS5 window" else signal.SIGTERM)
        for _ in range(16):
            await asyncio.sleep(0.5)
            if not (left := await apps_open()):
                break
    cache.clear()
    if left:
        raise Oops(f"Still open: {' and '.join(left)}. Close it on the PC.")


async def a_live(d):
    if (await OBS.req("GetStreamStatus"))["outputActive"]:
        return
    if not await picture(await ps5_window()):
        raise Oops("OBS can't see the PS5 yet. Wait 10 seconds and try again.")
    if (await OBS.req("GetCurrentProgramScene"))["currentProgramSceneName"] == "Starting Soon":   # start its countdown again
        await OBS.req("PressInputPropertiesButton", inputName="Starting Soon graphic", propertyName="refreshnocache")
    else:
        await OBS.req("SetCurrentProgramScene", sceneName="Starting Soon")
    await asyncio.sleep(1.5)
    if await OBS.req("StartStream") is None:
        raise Oops("OBS wouldn't start the stream. Run the check below.")
    for _ in range(20):
        await asyncio.sleep(0.5)
        st = await OBS.req("GetStreamStatus")
        if st["outputActive"] and st["outputBytes"]:
            return
    raise Oops("It didn't reach Twitch. Check the internet, then try again.")


async def a_stop(d):
    if (await OBS.req("GetStreamStatus"))["outputActive"] and await OBS.req("StopStream") is None:
        raise Oops("OBS wouldn't stop the stream. Try again.")


async def a_scene(d):
    name = d.get("name")
    if name not in SCENES + ["Instant Replay"]:
        raise Oops("Unknown scene.")
    if await OBS.req("SetCurrentProgramScene", sceneName=name) is None:
        raise Oops(f"OBS has no scene called {name}.")


async def a_sound(d):
    if d.get("name") not in ("Game", "Music"):
        raise Oops("Unknown sound.")
    if "level" in d:
        await OBS.req("SetInputVolume", inputName=d["name"], inputVolumeMul=(min(100, max(0, float(d["level"]))) / 100) ** 3)
    if "muted" in d:
        await OBS.req("SetInputMute", inputName=d["name"], inputMuted=bool(d["muted"]))


async def a_info(d):
    g, title, cat = (str(d.get(k, "")).strip() for k in ("game", "title", "category"))
    if not g or len(g) > 60:
        raise Oops("Type the game name first." if not g else "That game name is too long.")
    if TOKEN.exists():     # Twitch first: if it refuses, nothing has changed
        if not title or len(title) > 140:
            raise Oops("Type a title first." if not title else "Twitch titles stop at 140 letters.")
        gid = await find_category(cat or g)
        await helix("PATCH", "channels", {"game_id": gid, "title": title}, broadcaster_id=(await access())[1])
        cache.pop("twitch", None)
    tmp = GAME_JS.with_suffix(".js.tmp")
    tmp.write_text(f"window.GAME = {json.dumps(g, ensure_ascii=False)};\n")
    tmp.replace(GAME_JS)


async def a_connect(d):
    if connect.get("task") and not connect["task"].done():
        connect["task"].cancel()
    async with HTTP.post("https://id.twitch.tv/oauth2/device", data={"client_id": client()[0], "scopes": SCOPES}) as r:
        if r.status != 200:
            raise Oops("Twitch isn't answering. Try again.")
        j = await r.json()
    connect.update(note="", task=asyncio.create_task(connect_wait(j["device_code"], j["expires_in"], j["interval"])))
    return {"url": j["verification_uri"], "code": j["user_code"]}


async def a_check(d):
    live, groups = await CHECK.check()
    try:
        ending = (await OBS.req("GetCurrentProgramScene"))["currentProgramSceneName"] == "Ending"
    except (Oops, TypeError):
        ending = False

    def skip(c, title, text):   # Go live switches to Starting Soon, and leaving Ending brings the sound back
        return (title == "Scenes" and c == CHECK.LOOK) or (ending and "muted" in text)

    def here(text):             # the fixes in Stream Check are written for the PC
        text = text.replace("Open “OBS + PS5 (stream start)” from the app menu.", "Tap Get everything ready.")
        text = text.replace("Open Stream Game from the app menu and type it in.", "Tap Change and type it in.")
        return re.sub(r"Click the speaker icon next to (\w+) in OBS\.", r"Tap the speaker next to \1.", text).replace("press Check again", "tap Check again")
    v = CHECK.view(live, [(g, [(c, t, here(x)) for c, t, x in rows if not skip(c, t, x)]) for g, rows in groups])
    return {k: v[k] for k in ("head", "sub", "fix", "look")}


ACTIONS = {"open": a_open, "close": a_close, "live": a_live, "stop": a_stop, "scene": a_scene, "sound": a_sound, "info": a_info, "connect": a_connect, "say": a_say, "check": a_check}
busy = {}


# ---------- web ----------
@web.middleware
async def guard(req, handler):
    """Only this page may give orders: right address, and a header other websites can't send."""
    if req.host not in HOSTS or (req.method == "POST" and req.headers.get("X-Remote") != "1"):
        raise web.HTTPForbidden()
    r = await handler(req)
    if not r.prepared and (req.path == "/" or req.path.startswith("/api")):
        r.headers["Cache-Control"] = "no-store"
    return r


async def do(req):
    name = req.match_info["name"]
    if name not in ACTIONS:
        raise web.HTTPNotFound()
    lock = busy.setdefault(name, asyncio.Lock())
    if lock.locked() and name in ("open", "close", "live", "stop", "check"):   # a double tap
        return web.json_response({"error": "Already doing that."})
    async with lock:
        try:
            out = await ACTIONS[name](await req.json())
            return web.json_response(out or {})
        except Oops as e:
            return web.json_response({"error": str(e)})
        except (aiohttp.ClientError, asyncio.TimeoutError, TypeError, KeyError, ValueError, OSError) as e:
            print(name, type(e).__name__, flush=True)
            return web.json_response({"error": "That didn't work. Try again."})


async def state(req):
    s = await status()
    s["note"], s["problem"] = connect.get("note", ""), connect.pop("note2", "")   # a problem is shown once
    return web.json_response(s)


class Feed:
    """The moving preview: one grabber shared by every open page, on its own OBS connection so the buttons never wait for it.
    Runs only while a page is watching."""
    FPS = 60

    def __init__(self):
        self.viewers, self.task, self.new, self.jpg, self.n = 0, None, asyncio.Condition(), b"", 0

    async def grab(self):
        obs, scene, t = Obs(), None, time.monotonic()
        try:
            for i in itertools.count():
                try:
                    if i % 10 == 0:
                        scene = (await obs.req("GetCurrentProgramScene"))["currentProgramSceneName"]
                    at = time.monotonic() * 1000
                    r = await obs.req("GetSourceScreenshot", sourceName=scene, imageFormat="jpg", imageWidth=960, imageHeight=540, imageCompressionQuality=45)
                    self.jpg = struct.pack("<d", at) + base64.b64decode(r["imageData"].split(",", 1)[1])   # when it was taken, so the page can space frames evenly
                    self.n += 1
                    async with self.new:
                        self.new.notify_all()
                except (Oops, TypeError, KeyError):   # OBS closed or still starting
                    await asyncio.sleep(1)
                t = max(t + 1 / self.FPS, time.monotonic())
                await asyncio.sleep(t - time.monotonic())
        finally:
            await obs.drop()

    async def meters(self):
        """How loud Game and Music are for viewers (after slider, mute and filters), 20 times a second, as OBS's own meters show it."""
        while True:
            o = CHECK.OBS()
            try:
                await o.connect(HTTP)
                first = True
                async for m in o.ws:
                    d = json.loads(m.data)["d"]
                    if d.get("eventType") != "InputVolumeMeters":
                        continue
                    if not first:   # the first reading is garbage
                        await tell_pages({"vu": {i["inputName"]: max((c[1] for c in i["inputLevelsMul"]), default=0)
                                                 for i in d["eventData"]["inputs"] if i["inputName"] in ("Game", "Music")}})
                    first = False
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, TypeError, KeyError, ValueError):
                pass
            finally:
                if hasattr(o, "ws"):
                    await o.ws.close()
            await asyncio.sleep(2)   # OBS closed or still starting

    async def video(self, req):
        """A websocket of JPEGs. The page answers each one; at most 6 are on their way, so slow Wi-Fi drops frames instead of lagging."""
        if req.headers.get("Origin", "").split("//")[-1] not in HOSTS:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=10, compress=False)
        await ws.prepare(req)
        room = asyncio.Semaphore(6)

        async def send():
            seen = 0
            while True:
                await room.acquire()
                async with self.new:
                    await self.new.wait_for(lambda: self.n != seen)
                    seen, jpg = self.n, self.jpg
                await ws.send_bytes(jpg)

        self.viewers += 1
        if self.viewers == 1:
            self.task = asyncio.gather(self.grab(), self.meters())
        sender = asyncio.create_task(send())
        await ws.send_json({"all": list(CHAT)})
        OPEN.add(ws)
        try:
            async for _ in ws:
                room.release()
        finally:
            OPEN.discard(ws)
            sender.cancel()
            self.viewers -= 1
            if not self.viewers:
                self.task.cancel()
        return ws


FEED, OPEN = None, set()


async def hang_up(app):
    for ws in list(OPEN):   # otherwise a restart waits for the tablet to leave
        await ws.close()


MUSIC = {"GET": {"state", "library", "search"}, "POST": {"play", "queue", "cmd"}}


async def music(req):
    """The Apple Music remote's own API (port 5406), passed through so the phone needs one page."""
    name = req.match_info["name"]
    if name not in MUSIC[req.method]:
        raise web.HTTPNotFound()
    try:
        async with HTTP.request(req.method, f"http://127.0.0.1:5406/api/{name}", params=req.query,
                                json=await req.json() if req.method == "POST" else None) as r:
            return web.Response(status=r.status, body=await r.read(), content_type=r.content_type)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        raise web.HTTPServiceUnavailable()


async def art(req):
    if req.match_info["name"] not in ART:
        raise web.HTTPNotFound()
    return web.FileResponse(HERE / "art" / req.match_info["name"], headers={"Cache-Control": "max-age=86400"})


def file(name):
    async def h(req):
        return web.FileResponse(HERE / name)
    return h


async def manifest(req):
    return web.json_response({"name": "Stream Remote", "short_name": "Stream", "display": "fullscreen", "start_url": "/", "background_color": "#0b080a",
                              "theme_color": "#0b080a", "icons": [{"src": "/logo-256.png", "sizes": "256x256", "type": "image/png"}]})


async def session(app):
    global HTTP
    HTTP = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12))
    chat = asyncio.create_task(read_chat())
    yield
    chat.cancel()
    await OBS.drop()
    await HTTP.close()


def make_app():
    global FEED
    FEED = Feed()
    app = web.Application(middlewares=[guard])
    app.cleanup_ctx.append(session)
    app.on_shutdown.append(hang_up)
    app.add_routes([web.get("/", file("index.html")), web.get("/api/state", state), web.get("/api/video", FEED.video), web.post("/api/do/{name}", do),
                    web.get("/api/music/{name}", music, allow_head=False), web.post("/api/music/{name}", music),
                    web.get("/art/{name}", art), web.get("/manifest.json", manifest)] + [web.get("/" + n, file(n)) for n in ("Oswald.ttf", "Inter-latin.woff2", "logo-256.png")])
    return app


if __name__ == "__main__":
    web.run_app(make_app(), host="127.0.0.1", port=PORT, print=None)
