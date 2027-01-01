#!/bin/bash
# GPU stress test: vkmark on a loop for N minutes (default 10), sensors logged every 5 s.
# Stops early if the GPU passes LIMIT °C (default 88). Usage: ~/homelab/gpu/stress.sh [minutes]
MIN=${1:-10}; LIMIT=${LIMIT:-88}
command -v vkmark >/dev/null || { echo "vkmark missing: sudo ~/homelab/gpu/install.sh"; exit 1; }
for c in /sys/class/drm/card*; do [[ $(basename "$c") == *-* ]] && continue; [[ $(cat "$c/device/vendor") == 0x1002 ]] && d=$c/device; done
h=$(ls -d "$d"/hwmon/hwmon* | head -1); cpu=$(grep -l coretemp /sys/class/hwmon/hwmon*/name | head -1 | xargs dirname)
mkdir -p ~/homelab/gpu/logs; log=~/homelab/gpu/logs/stress-$(date +%F_%H%M)-$(cat "$d/device").csv
echo "sec,gpu_c,fan_rpm,gpu_w,sclk_mhz,cpu_c" > "$log"
( while :; do vkmark >/dev/null 2>&1; done ) & loop=$!
trap 'pkill -P $loop; kill $loop 2>/dev/null; wait $loop 2>/dev/null' EXIT
echo "Stress test for $MIN min (stops over $LIMIT °C). Log: $log"
end=$((SECONDS + MIN*60))
while (( SECONDS < end )); do
  sleep 5; t=$(( $(cat "$h/temp1_input")/1000 ))
  echo "$SECONDS,$t,$(cat "$h/fan1_input" 2>/dev/null),$(( $(cat "$h/power1_average" 2>/dev/null || cat "$h/power1_input")/1000000 )),$(( $(cat "$h/freq1_input" 2>/dev/null || echo 0)/1000000 )),$(( $(cat "$cpu/temp1_input")/1000 ))" >> "$log"
  printf '\r  %3ds  GPU %s °C  fan %s rpm   ' "$SECONDS" "$t" "$(cat "$h/fan1_input" 2>/dev/null)"
  (( t >= LIMIT )) && { echo; echo "STOPPED: GPU hit $t °C"; break; }
done; echo
awk -F, 'NR>1{n++; if($2>mt)mt=$2; if($3>mf)mf=$3; w+=$4; s+=$5; if(!ms||$5<ms)ms=$5; if($6>mc)mc=$6}
  END{printf "Max GPU %d °C, max fan %d rpm, avg %.0f W, clock avg %.0f / min %d MHz, max CPU %d °C (%d samples)\n", mt,mf,w/n,s/n,ms,mc,n}' "$log"
