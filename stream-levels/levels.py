#!/home/shanerunham/.local/share/homelab-bot-venv/bin/python
"""Audio levels for the DPGS v2 stream graphics (visualiser + sound-state badge).
Reads the two PipeWire monitors OBS records (stream_mix = game via chiaki-ng, music_mix = music via Brave) at 16 kHz mono,
and sends {"g": game level, "m": music level, "b": [16 bands]} (all 0-1) to every client of ws://127.0.0.1:5407 about 20 times a second.
Local only; reads audio levels, never records or stores audio."""
import asyncio, json
import numpy as np
from aiohttp import web

RATE, HOP, N = 16000, 800, 1024                     # 50 ms hops, 1024-point FFT window
EDGES = np.geomspace(60, 7000, 17)                  # 16 log-spaced bands, 60 Hz - 7 kHz
FREQ = np.fft.rfftfreq(N, 1 / RATE)
BANDS = [np.where((FREQ >= a) & (FREQ < b))[0] for a, b in zip(EDGES[:-1], EDGES[1:])]
WIN = np.hanning(N).astype(np.float32)
buf = {"stream_mix": np.zeros(N, np.float32), "music_mix": np.zeros(N, np.float32)}
clients: set = set()

async def reader(sink):
    while True:
        p = await asyncio.create_subprocess_exec("parec", "-d", sink + ".monitor", "--format=float32le", f"--rate={RATE}", "--channels=1",
                                                 "--latency-msec=50", "--raw", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            while True:
                b = await p.stdout.readexactly(HOP * 4)
                buf[sink] = np.concatenate([buf[sink][HOP:], np.frombuffer(b, np.float32)])
        except Exception:
            pass
        finally:
            if p.returncode is None: p.kill()
        buf[sink] = np.zeros(N, np.float32)
        await asyncio.sleep(3)                       # sink missing (e.g. after a PipeWire restart): retry

def level(x):
    rms = float(np.sqrt(np.mean(x[-HOP:] ** 2)))
    return round(min(1.0, rms * 4), 3)               # rms 0.01 (-40 dBFS) -> 0.04, the badge's "present" threshold

async def broadcaster():
    while True:
        await asyncio.sleep(0.05)
        if not clients: continue
        g, m = buf["stream_mix"], buf["music_mix"]
        spec = np.abs(np.fft.rfft((g + m) * WIN)) / (N / 4)
        db = 20 * np.log10(np.array([spec[i].mean() if len(i) else 0 for i in BANDS]) + 1e-9)
        bands = np.clip((db + 62) / 52, 0, 1).round(3).tolist()
        msg = json.dumps({"g": level(g), "m": level(m), "b": bands})
        for ws in list(clients):
            try: await ws.send_str(msg)
            except Exception: clients.discard(ws)

async def handle(request):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    clients.add(ws)
    try:
        async for _ in ws: pass
    finally:
        clients.discard(ws)
    return ws

async def main():
    app = web.Application(); app.router.add_get("/", handle)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 5407).start()
    await asyncio.gather(reader("stream_mix"), reader("music_mix"), broadcaster())

asyncio.run(main())
