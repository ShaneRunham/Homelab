#!/bin/bash
# One-time sudo setup so Claude can drive the desktop (mouse, keyboard, window control).
# Run:  sudo ~/homelab/desktop-control/install.sh
# Undo: sudo dnf remove ydotool kdotool; sudo rm /etc/udev/rules.d/71-uinput-uaccess.rules /etc/modules-load.d/uinput.conf; sudo udevadm control --reload
set -e
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
USER_NAME=${SUDO_USER:-shanerunham}
dnf5 install -y ydotool kdotool
# /dev/uinput usable by the logged-in user (no group membership needed)
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' > /etc/udev/rules.d/71-uinput-uaccess.rules
echo uinput > /etc/modules-load.d/uinput.conf
modprobe uinput
udevadm control --reload
udevadm trigger --name-match=uinput
sleep 1
getfacl /dev/uinput 2>/dev/null | grep -q "user:$USER_NAME" && echo "OK: $USER_NAME can use /dev/uinput" || echo "WARN: no ACL for $USER_NAME yet (log out and in, then re-check: getfacl /dev/uinput)"
