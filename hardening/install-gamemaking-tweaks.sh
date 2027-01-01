#!/bin/bash
# Game-making tweaks (2027-01-01). Run: sudo ~/homelab/hardening/install-gamemaking-tweaks.sh
# 1. GameMode: Vinegar (Studio) asks it to raise Studio's priority while Studio runs.
#    Undo: sudo dnf remove gamemode
# 2. zram swap uses zstd (packs ~30-50% more than lzo-rle).
#    Undo: sudo rm /etc/systemd/zram-generator.conf && reboot
set -e
[ "$EUID" -eq 0 ] || { echo "Run with sudo"; exit 1; }

dnf install -y gamemode
usermod -aG gamemode shanerunham 2>/dev/null || true

cat > /etc/systemd/zram-generator.conf <<'CONF'
[zram0]
zram-size = min(ram, 8192)
compression-algorithm = zstd
CONF
systemctl daemon-reload
# Re-create the swap now if it's nearly empty, otherwise leave it for the next reboot.
USED_KB=$(awk '/zram0/{print $4}' /proc/swaps)
if [ "${USED_KB:-0}" -lt 512000 ]; then
  systemctl restart systemd-zram-setup@zram0.service
  echo "zram restarted now"
else
  echo "zram holds ${USED_KB} KB; zstd starts at next reboot"
fi
zramctl
echo "Done. Log out and back in once so the gamemode group applies."
