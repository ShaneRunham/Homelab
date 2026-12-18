#!/bin/bash
# Auto-reboot after a hard freeze (added 17 Dec 2026, after the 16 Dec 17:42 freeze, before the DPGS launch).
# - systemd pets the motherboard's hardware watchdog (/dev/watchdog0, intel_oc_wdt); if the whole PC
#   locks up, the board resets it about 1-2 minutes later.
# - kernel panics reboot after 10 s instead of hanging.
# The bot (linger) and hq-golive.timer (Persistent) start again by themselves after a reboot.
# Undo: sudo rm /etc/systemd/system.conf.d/watchdog.conf /etc/sysctl.d/90-panic-reboot.conf && sudo systemctl daemon-reexec && sudo sysctl -w kernel.panic=0
set -e
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
mkdir -p /etc/systemd/system.conf.d
cat > /etc/systemd/system.conf.d/watchdog.conf <<'EOF'
[Manager]
RuntimeWatchdogSec=60s
RebootWatchdogSec=2min
EOF
echo "kernel.panic = 10" > /etc/sysctl.d/90-panic-reboot.conf
sysctl -q -p /etc/sysctl.d/90-panic-reboot.conf
systemctl daemon-reexec
sleep 1
systemctl show -p RuntimeWatchdogUSec
sysctl kernel.panic
echo "Done."
