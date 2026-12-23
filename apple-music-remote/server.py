"""Phone remote for Apple Music running in a dedicated Brave profile (debug port 9333, localhost only).
Drives the logged-in music.apple.com tab via Chrome DevTools and MusicKit JS. Listens on 127.0.0.1:5406."""
import json, aiohttp
from pathlib import Path
from aiohttp import web

CDP = "http://127.0.0.1:9333"
HERE = Path(__file__).parent
HOME_URL = "https://music.apple.com/gb/home"


async def evaluate(js):
    async with aiohttp.ClientSession() as s:
        try:
            tabs = await (await s.get(f"{CDP}/json")).json()
        except aiohttp.ClientError:
            raise web.HTTPServiceUnavailable(text="Music browser is not running")
        tab = next((t for t in tabs if t["type"] == "page" and "music.apple.com" in t["url"]), None)
        if not tab:
            await s.put(f"{CDP}/json/new?{HOME_URL}")
            raise web.HTTPServiceUnavailable(text="Opening Apple Music, sign in on the PC then retry")
        async with s.ws_connect(tab["webSocketDebuggerUrl"], max_msg_size=0) as ws:
            await ws.send_json({"id": 1, "method": "Runtime.evaluate", "params": {
                "expression": js, "awaitPromise": True, "returnByValue": True}})
            async for m in ws:
                d = json.loads(m.data)
                if d.get("id") == 1:
                    r = d["result"]
                    if "exceptionDetails" in r:
                        raise web.HTTPBadGateway(text=str(r["exceptionDetails"].get("exception", {}).get("description", "js error")))
                    return r["result"].get("value")


MK = "MusicKit.getInstance()"
STATE = f"""(()=>{{const m={MK};const n=m.nowPlayingItem;const a=n&&n.attributes;
return {{playing:m.isPlaying,pos:m.currentPlaybackTime,len:m.currentPlaybackDuration,vol:m.volume,
title:a&&a.name,artist:a&&a.artistName,album:a&&a.albumName,art:a&&a.artwork&&a.artwork.url}}}})()"""


async def state(_):
    return web.json_response(await evaluate(STATE) or {})


async def library(req):
    kind = req.query.get("type", "songs")
    if kind not in ("songs", "playlists", "albums"):
        raise web.HTTPBadRequest()
    off = int(req.query.get("offset", 0))
    js = f"""(async()=>{{const r=await {MK}.api.music('/v1/me/library/{kind}',{{limit:100,offset:{off}}});
const d=r.data;return {{next:!!(d.next),items:d.data.map(x=>({{id:x.id,name:x.attributes.name,
artist:x.attributes.artistName||x.attributes.curatorName||'',album:x.attributes.albumName||'',
art:x.attributes.artwork&&x.attributes.artwork.url}}))}}}})()"""
    return web.json_response(await evaluate(js))


async def play(req):
    b = await req.json()
    kind, id_ = b["kind"], b["id"]
    if kind not in ("song", "playlist", "album") or not all(c.isalnum() or c in ".-_" for c in id_):
        raise web.HTTPBadRequest()
    js = f"""(async()=>{{const m={MK};await m.setQueue({{{kind}:'{id_}'}});await m.play();return true}})()"""
    return web.json_response(await evaluate(js))


async def search(req):
    """Songs matching ?q= from the whole Apple Music catalogue (used by the Twitch bot's !sr); ?lib=1 searches only the library."""
    term = req.query.get("q", "").strip()[:100]
    if not term:
        raise web.HTTPBadRequest()
    lib = bool(req.query.get("lib"))
    js = f"""(async()=>{{const m={MK};const lib={json.dumps(lib)};
const path=lib?'/v1/me/library/search':'/v1/catalog/'+m.storefrontId+'/search';const key=lib?'library-songs':'songs';
const r=await m.api.music(path,{{term:{json.dumps(term)},types:key,limit:5}});
const d=((r.data.results||{{}})[key]||{{}}).data||[];
return d.map(x=>({{id:x.id,name:x.attributes.name,artist:x.attributes.artistName,ms:x.attributes.durationInMillis||0}}))}})()"""
    return web.json_response(await evaluate(js) or [])


async def queue(req):
    """Add a library song after what's playing (or start it if nothing is). Returns how many songs are ahead of it."""
    body = await req.json()
    id_, cap = body.get("id", ""), int(body.get("max", 10))
    if not id_ or not all(c.isalnum() or c in ".-_" for c in id_):
        raise web.HTTPBadRequest()
    js = f"""(async()=>{{const m={MK};
if(m.nowPlayingItem){{const q0=m.queue;if(q0.items.length-q0.position-2>={cap})return {{full:true}};await m.playLater({{song:'{id_}'}});const q=m.queue;return {{ahead:Math.max(0,q.items.length-q.position-2)}}}}
await m.setQueue({{song:'{id_}'}});await m.play();return {{ahead:0}}}})()"""
    return web.json_response(await evaluate(js))


CMDS = {"play": "m.play()", "pause": "m.pause()", "next": "m.skipToNextItem()", "prev": "m.skipToPreviousItem()"}


async def cmd(req):
    b = await req.json()
    c = b.get("cmd")
    if c in CMDS:
        js = f"(async()=>{{const m={MK};await {CMDS[c]};return true}})()"
    elif c == "seek":
        js = f"(async()=>{{await {MK}.seekToTime({float(b['value'])});return true}})()"
    elif c == "volume":
        js = f"(()=>{{{MK}.volume=Math.max(0,Math.min(1,{float(b['value'])}));return true}})()"
    else:
        raise web.HTTPBadRequest()
    return web.json_response(await evaluate(js))


async def index(_):
    return web.FileResponse(HERE / "index.html")


app = web.Application()
app.add_routes([web.get("/", index), web.get("/api/state", state), web.get("/api/library", library),
                web.post("/api/play", play), web.get("/api/search", search), web.post("/api/queue", queue), web.post("/api/cmd", cmd)])
if __name__ == "__main__":
    web.run_app(app, host="127.0.0.1", port=5406, print=None)
