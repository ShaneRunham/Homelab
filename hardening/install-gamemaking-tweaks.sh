#!/bin/bash
# Game-making tweaks (2027-01-01). Run: sudo ~/homelab/hardening/install-gamemaking-tweaks.sh
# 1. GameMode: Vinegar (Studio) asks it to raise Studio's priority while Studio runs.
#    Undo: sudo dnf remove gamemode
# 2. zram swap uses zstd (packs ~30-50% more than lzo-rle).
#    Undo: sudo rm /etc/systemd/zram-generator.conf && reboot
# 3. ntsync: Studio's Wine (Kombucha 11.20) syncs threads in the kernel instead of via wineserver.
#    Undo: sudo rm /etc/modules-load.d/ntsync.conf /etc/udev/rules.d/60-ntsync.rules && reboot
# 4. ABRT off: it re-processed every Brave/VS Code crash dump (~360 MB RAM). systemd-coredump
#    still keeps them (coredumpctl list) and KDE's crash dialog still works.
#    Undo: sudo systemctl enable --now abrtd abrt-journal-core abrt-oops abrt-xorg abrt-vmcore
# 5. rsyslog off: it copied the (persistent) journal into /var/log/messages, ~69 MB/week of extra
#    SSD writes. journalctl keeps everything. Undo: sudo systemctl enable --now rsyslog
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
# ntsync
echo ntsync > /etc/modules-load.d/ntsync.conf
echo 'KERNEL=="ntsync", MODE="0666"' > /etc/udev/rules.d/60-ntsync.rules
udevadm control --reload
modprobe ntsync
ls -l /dev/ntsync

# ABRT and rsyslog
systemctl disable --now abrtd abrt-journal-core abrt-oops abrt-xorg abrt-vmcore
systemctl disable --now rsyslog

echo "Done. Log out and back in once (gamemode group). Studio picks up ntsync on its next start."
