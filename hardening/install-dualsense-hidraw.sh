#!/bin/bash
# Lets your user read the DualSense's raw HID channel (hidraw), so chiaki-ng can see the TOUCHPAD CLICK
# (over Bluetooth the kernel puts the click on a separate device that SDL ignores). Added 2026-12-22.
# Run:  sudo ~/homelab/hardening/install-dualsense-hidraw.sh      Undo: sudo rm /etc/udev/rules.d/70-dualsense-uaccess.rules && sudo udevadm control --reload
set -e
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
cat > /etc/udev/rules.d/70-dualsense-uaccess.rules <<'RULES'
# DualSense / DualSense Edge, USB and Bluetooth
KERNEL=="hidraw*", ATTRS{idVendor}=="054c", ATTRS{idProduct}=="0ce6|0df2", TAG+="uaccess"
KERNEL=="hidraw*", KERNELS=="*054C:0CE6*", TAG+="uaccess"
KERNEL=="hidraw*", KERNELS=="*054C:0DF2*", TAG+="uaccess"
RULES
udevadm control --reload
udevadm trigger --subsystem-match=hidraw --action=change
echo "done. Turn the controller off and on (hold PS button ~10 s, then press it), restart chiaki-ng."
