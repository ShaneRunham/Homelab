#!/bin/bash
# One-off, with sudo: sudo ~/homelab/gpu/install.sh
# Installs vkmark (stress test) and gpu-powercap.service, which caps an RX 580 at 85% of its default power
# limit at every boot and does nothing on any other card (safe to run before the card is fitted).
# Undo: sudo systemctl disable --now gpu-powercap; sudo rm /etc/systemd/system/gpu-powercap.service /usr/local/bin/gpu-powercap; reboot (cap returns to default)
set -e
[[ $EUID -eq 0 ]] || { echo "Run it with sudo."; exit 1; }
dnf install -y vkmark
install -m 755 "$(dirname "$(readlink -f "$0")")/gpu-powercap" /usr/local/bin/gpu-powercap
cat > /etc/systemd/system/gpu-powercap.service <<'UNIT'
[Unit]
Description=Cap the RX 580 power limit (~/homelab/gpu)
After=systemd-udev-settle.service systemd-modules-load.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/gpu-powercap

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now gpu-powercap.service
journalctl -u gpu-powercap -b --no-pager -q | tail -3
echo "Done."
