#!/bin/bash
# After fitting a card: is it detected, on the right driver and link, with video decode/encode and the power cap?
# No sudo. Usage: ~/homelab/gpu/check.sh
for c in /sys/class/drm/card*; do
  [[ $(basename "$c") == *-* ]] && continue; d=$c/device
  [[ $(cat "$d/vendor" 2>/dev/null) == 0x1002 ]] || continue
  h=$(ls -d "$d"/hwmon/hwmon* 2>/dev/null | head -1)
  echo "== $(basename "$c"): $(lspci -s "$(basename "$(readlink -f "$d")")" | cut -d: -f3-)"
  echo "   id $(cat "$d/device") rev $(cat "$d/revision"), driver $(basename "$(readlink -f "$d/driver")")"
  echo "   PCIe link $(cat "$d/current_link_speed") x$(cat "$d/current_link_width") (max $(cat "$d/max_link_speed") x$(cat "$d/max_link_width"))"
  echo "   VRAM $(( $(cat "$d/mem_info_vram_total")/1048576 )) MiB, $(( $(cat "$d/mem_info_vram_used")/1048576 )) MiB used"
  echo "   power cap $(( $(cat "$h/power1_cap")/1000000 )) W (default $(( $(cat "$h/power1_cap_default" 2>/dev/null || cat "$h/power1_cap_max")/1000000 )) W)"
  echo "   now: $(( $(cat "$h/temp1_input")/1000 )) °C, fan $(cat "$h/fan1_input" 2>/dev/null) rpm, $(( $(cat "$h/power1_average" 2>/dev/null || cat "$h/power1_input")/1000000 )) W"
done
echo "== Vulkan: $(vulkaninfo --summary 2>/dev/null | grep -m1 deviceName | cut -d= -f2)"
echo "== Video (VA-API):"; vainfo 2>/dev/null | grep -E 'VAProfile(H264High|HEVCMain|HEVCMain10|AV1)' | sed 's/^ */   /'
echo "== Crashes this boot: $(journalctl -b --no-pager -q | grep -cE 'CS has been rejected|amdgpu.*(ring .* timeout|GPU reset)')"
systemctl is-enabled gpu-powercap.service &>/dev/null && echo "== gpu-powercap: $(journalctl -u gpu-powercap -b --no-pager -q -o cat | grep "^gpu-powercap:" | tail -1)" || echo "== gpu-powercap.service not installed (sudo ~/homelab/gpu/install.sh)"
