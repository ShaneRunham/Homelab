#!/bin/bash
# Turn back on the Amazon apps switched off on the Fire TV 4K Max, 2026-12-27. Needs ADB debugging on.
D=${1:-192.168.0.120:5555}; adb connect $D
for p in com.amazon.shoptv.client com.amazon.shoptv.firetv.client com.amazon.minitv.android.app com.amazon.tahoe com.amazon.bueller.photos com.amazon.gamehub com.amazon.smarthomemapviewapp com.amazon.tv.acr; do adb -s $D shell "pm enable --user 0 $p"; done
