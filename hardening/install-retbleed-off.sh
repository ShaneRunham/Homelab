#!/bin/bash
# Turn off the Retbleed mitigation (2027-01-01, Shane's choice). On this Skylake i5-6400 the kernel
# uses IBRS for it, which slows every syscall; Wine (Roblox Studio) makes many. Trade-off: a program
# already running on this PC could in theory read kernel memory. Not reachable from outside.
# Run: sudo ~/homelab/hardening/install-retbleed-off.sh, then reboot.
# Check after reboot: cat /sys/devices/system/cpu/vulnerabilities/retbleed   (says "Vulnerable")
# Undo: sudo grubby --update-kernel=ALL --remove-args="retbleed=off" && reboot
set -e
[ "$EUID" -eq 0 ] || { echo "Run with sudo"; exit 1; }
grubby --update-kernel=ALL --args="retbleed=off"
grubby --info=DEFAULT | grep -E '^(kernel|args)'
echo "Done. Reboot to apply."
