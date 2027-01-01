#!/usr/bin/env python3
"""Before/after table from MangoHud logs (bench.conf). Usage: bench-compare.py [game-exe-prefix]
Reads ~/.var/app/com.valvesoftware.Steam/mangologs/*.csv (per-frame logs, not *_summary.csv)."""
import csv, glob, os, statistics, sys
pre = sys.argv[1] if len(sys.argv) > 1 else ""
logs = sorted(f for f in glob.glob(os.path.expanduser("~/.var/app/com.valvesoftware.Steam/mangologs/*.csv"))
              if not f.endswith("_summary.csv") and os.path.basename(f).startswith(pre))
print(f"{'log':48} {'gpu':24} {'min':>4} {'avg':>5} {'1%low':>6} {'maxC':>5} {'VRAM':>6}")
for f in logs:
    with open(f) as fh:
        rows = list(fh)
    gpu = rows[1].split(",")[2].strip() if len(rows) > 1 else "?"   # system-info line: os,cpu,gpu,...
    i = next((n for n, r in enumerate(rows) if r.startswith("fps,")), None)
    if i is None: continue
    data = [r for r in csv.DictReader(rows[i:]) if r["fps"].replace(".", "", 1).isdigit()]  # drop repeated headers
    if len(data) < 100: continue                      # skip the tiny logs MangoHud writes at launch
    ft = sorted(float(r["frametime"]) for r in data)
    fps = [float(r["fps"]) for r in data]
    low1 = 1000 / statistics.mean(ft[int(len(ft) * .99):])
    temp = max(float(r.get("gpu_temp") or 0) for r in data)
    vram = max(float(r.get("gpu_vram_used") or 0) for r in data)
    print(f"{os.path.basename(f)[:48]:48} {gpu[:24]:24} {min(fps):4.0f} {len(ft)/(sum(ft)/1000):5.1f} {low1:6.1f} {temp:5.0f} {vram:5.2f}G")
