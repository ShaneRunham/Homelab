#!/usr/bin/env bash
# homelab-doctor: one health check for the PC and homelab.
# Services and containers, backup age, SATA errors, the "Gotchas" in ~/CLAUDE.md and patches that updates undo.
# Read-only, no sudo. Exit code = number of BAD lines.

bad=0
ok()   { printf '  \e[32mOK\e[0m    %s\n' "$*"; }
warn() { printf '  \e[33mWARN\e[0m  %s\n' "$*"; }
fail() { printf '  \e[31mBAD\e[0m   %s\n' "$*"; bad=$((bad+1)); }

echo "== Services, backup, disks"
for u in claude-chat-ping syncthing app-dev.lizardbyte.app.Sunshine; do
  systemctl --user is-active --quiet "$u" && ok "$u running" || fail "$u not running (systemctl --user status $u)"
done
# DPGS bot: disabled here = the PC is the fallback (bot runs on the server in dpgs-vps/ovh-ip); rollback-to-pc.sh enables it
if systemctl --user is-enabled --quiet inspect-bot; then
  systemctl --user is-active --quiet inspect-bot && ok "inspect-bot running (PC is main)" || fail "inspect-bot not running (systemctl --user status inspect-bot)"
elif systemctl --user is-active --quiet inspect-bot; then
  fail "inspect-bot running on the PC while $(cat ~/homelab/dpgs-vps/ovh-ip 2>/dev/null) is main: two bots on one token, stop it (systemctl --user stop inspect-bot)"
else ok "inspect-bot off (PC is the fallback, live on $(cat ~/homelab/dpgs-vps/ovh-ip 2>/dev/null))"; fi
for c in forgejo forgejo-runner; do
  [[ $(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null) == true ]] && ok "container $c running" \
    || fail "container $c not running (cd ~/homelab && docker compose up -d)"
done
latest=/mnt/storage/backups/fedora/latest
if [[ -e $latest ]]; then
  age=$(( ($(date +%s) - $(stat -c %Y "$(readlink -f "$latest")")) / 3600 ))
  [[ $age -le 26 ]] && ok "last backup ${age} h ago" || fail "last backup ${age} h ago (journalctl -u homelab-backup)"
else fail "can't find $latest: is /mnt/storage mounted?"; fi
# Boot SSD's SATA port, found at run time (letters and ports change when drives move, e.g. 2027-01-01)
ssd=$(lsblk -no PKNAME "$(findmnt -no SOURCE / | sed 's/\[.*//')" 2>/dev/null | head -1)
ssd_ata=$(readlink -f "/sys/block/$ssd" 2>/dev/null | grep -oE 'ata[0-9]+' | head -1)
ssd_host=$(readlink -f "/sys/block/$ssd" 2>/dev/null | grep -oE 'host[0-9]+' | head -1)
sata=$(journalctl _TRANSPORT=kernel --since -24h -g 'ata[0-9]+: SError' -q --no-pager 2>/dev/null | grep -c ' kernel: ata')
[[ $sata -eq 0 ]] && ok "no SATA link errors in 24 h" || warn "$sata SATA link error line(s) in 24 h (boot SSD $ssd = ${ssd_ata:-?}: check its cable)"
systemctl is-failed --quiet homelab-smart-check.service && fail "last disk-health check failed (journalctl -u homelab-smart-check)" \
  || ok "disk-health check not failing"

echo "== Kernel and desktop"
k=$(uname -r)
if rpm -q "kernel-modules-$k" >/dev/null 2>&1; then ok "kernel $k has kernel-modules"
else fail "kernel $k has no kernel-modules package: install kernel kernel-modules kernel-modules-extra for it"; fi
lsmod | grep -q '^amdgpu' && ok "amdgpu loaded" || fail "amdgpu not loaded (GPU driver missing)"
[[ -e /sys/class/net/wlp3s0 ]] && ok "Wi-Fi wlp3s0 present" || fail "Wi-Fi wlp3s0 missing (services use 192.168.0.10)"
# Only plasmashell's rejects mean the kernel crashes Plasma; other apps (e.g. chiaki-ng) can hit it too
cs=$(journalctl -b -q --no-pager _COMM=plasmashell -g 'CS has been rejected' 2>/dev/null | wc -l)
# Since the 23 Dec firmware/Mesa update this also happens on 7.2.15 (the known-good kernel), so switching kernel isn't the fix there
if [[ $cs -eq 0 ]]; then ok "no Plasma 'CS has been rejected' errors this boot"
elif [[ $k == 7.2.15-* ]]; then warn "$cs Plasma 'CS has been rejected' errors this boot on $k: the 23 Dec firmware/Mesa issue, not the kernel; if Plasma keeps crashing see ~/CLAUDE.md Gotchas"
else fail "$cs Plasma 'CS has been rejected' errors this boot on kernel $k: try 7.2.15 (sudo grubby --set-default /boot/vmlinuz-7.2.15-200.fc44.x86_64); see ~/CLAUDE.md Gotchas"; fi
other=$(journalctl -b -q --no-pager -g 'CS has been rejected' 2>/dev/null | grep -v ' plasmashell\[' | awk '{split($5, a, /[\[:]/); print a[1]}' | sort | uniq -c | awk '{printf "%s%s x%s", (NR>1?", ":""), $2, $1}')
[[ -n $other ]] && echo "  info  'CS has been rejected' from other apps this boot (not Plasma): $other"

d=$(cat /run/kernel-default 2>/dev/null)
if [[ -z $d ]]; then warn "can't read /run/kernel-default (homelab-kernel-default.timer)"
elif [[ ${d#/boot/vmlinuz-} == "$k" ]]; then ok "default kernel = running kernel"
else warn "next boot uses ${d#/boot/vmlinuz-}, not $k: test it, or keep this one with sudo grubby --set-default /boot/vmlinuz-$k"; fi
st=$(cat /var/lib/homelab/update-snapshot.status 2>/dev/null)
[[ -z $st || $st == ok* ]] && ok "last pre-update snapshot: ${st:-none yet}" || fail "pre-update snapshot failed: $st"

echo "== Hardware open items"
aer=$(grep -oP 'TOTAL_ERR_COR \K\d+' /sys/bus/pci/devices/0000:03:00.0/aer_dev_correctable 2>/dev/null)
if [[ -z $aer ]]; then warn "can't read the Wi-Fi card's PCIe error count"
elif [[ $aer -eq 0 ]]; then ok "Wi-Fi card PCIe errors: 0 this boot"
else warn "Wi-Fi card PCIe errors: $aer this boot (pcie_aspm=off should keep this at 0)"; fi
lpm=$(cat "/sys/class/scsi_host/$ssd_host/link_power_management_policy" 2>/dev/null)
echo "  info  boot SSD $ssd link power policy (${ssd_ata:-?}/${ssd_host:-?}): ${lpm:-?}"

echo "== Sunshine"
bin=$(readlink -f "$(command -v sunshine)" 2>/dev/null)
getcap "$bin" 2>/dev/null | grep -q cap_sys_admin && ok "cap_sys_admin set" \
  || fail "Sunshine lost cap_sys_admin (dnf upgrade): sudo ~/homelab/streaming/install.sh"
grep -qE '^\s*capture\s*=\s*kms' ~/.config/sunshine/sunshine.conf 2>/dev/null && ok "capture = kms" \
  || fail "sunshine.conf lacks 'capture = kms' (portal capture stalls at startup)"

echo "== Patches that updates undo"
oi=$(ls ~/.local/share/pipx/venvs/open-interpreter/lib/python*/site-packages/interpreter/core/llm/run_text_llm.py 2>/dev/null | head -1)
if [[ -z $oi ]]; then warn "Open Interpreter not found"
elif [[ ! -e $oi.orig ]]; then warn "Open Interpreter parser: no .orig, patch state unknown (pipx reinstall?)"
elif cmp -s "$oi" "$oi.orig"; then fail "Open Interpreter parser patch undone (pipx upgrade): code blocks will be cut off"
else ok "Open Interpreter parser patch in place"; fi

echo "== Git (uncommitted changes)"
for r in ~/homelab; do
  n=$(git -C "$r" status --porcelain 2>/dev/null | wc -l)
  [[ $n -eq 0 ]] && ok "${r/#$HOME/\~} clean" || warn "${r/#$HOME/\~}: $n uncommitted file(s) (nightly catch-up at 03:20)"
done

echo
[[ $bad -eq 0 ]] && echo "All clear." || echo "$bad problem(s)."
exit $bad
