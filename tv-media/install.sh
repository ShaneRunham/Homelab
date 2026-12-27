#!/bin/bash
# Share the films and series with Kodi on the LG TV and the Fire TV 4K Max, read-only.
# Run: sudo ~/homelab/tv-media/install.sh      Undo: sudo ~/homelab/tv-media/install.sh --undo
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
CONF=/etc/samba/smb.conf
OWNER=shanerunham
ENVF=/home/$OWNER/homelab/tv-media/.env
MEDIA=/mnt/storage/media
TV="192.168.0.108 192.168.0.120"   # LG TV, Fire TV 4K Max
mark_b='# >>> tv-media'; mark_e='# <<< tv-media'

if [ "${1:-}" = "--undo" ]; then
  sed -i "/^$mark_b/,/^$mark_e/d" "$CONF"
  smbpasswd -x koditv || true
  userdel koditv || true
  semanage fcontext -d "$MEDIA/(movies|tv)(/.*)?" || true
  semanage fcontext -d "$MEDIA" || true
  rm -f "$ENVF"
  systemctl reload smb
  echo "Undone. (File labels stay; they are harmless.)"; exit 0
fi

mountpoint -q /mnt/storage || { echo "/mnt/storage is not mounted."; exit 1; }
cp -n "$CONF" "$CONF.before-tv-media"

# A login only for the TV: no shell, no home, separate password.
id koditv &>/dev/null || useradd --system --no-create-home --shell /sbin/nologin koditv
# Keep the existing password on a re-run, or Kodi on the TV would lose access.
PW=$(sed -n 's/^KODI_SMB_PASS=//p' "$ENVF" 2>/dev/null || true)
[ -n "$PW" ] || PW=$(head -c 512 /dev/urandom | tr -dc 'a-km-z2-9' | head -c 16)
printf '%s\n%s\n' "$PW" "$PW" | smbpasswd -s -a koditv >/dev/null
umask 077; printf 'KODI_SMB_USER=koditv\nKODI_SMB_PASS=%s\n' "$PW" > "$ENVF"
chown $OWNER: "$ENVF"; chmod 600 "$ENVF"

# SELinux: let Samba read these folders only.
restorecon /mnt/storage || true
semanage fcontext -a -t samba_share_t "$MEDIA" 2>/dev/null || semanage fcontext -m -t samba_share_t "$MEDIA"
semanage fcontext -a -t samba_share_t "$MEDIA/(movies|tv)(/.*)?" 2>/dev/null || semanage fcontext -m -t samba_share_t "$MEDIA/(movies|tv)(/.*)?"
restorecon "$MEDIA"; restorecon -R "$MEDIA/movies" "$MEDIA/tv"

sed -i "/^$mark_b/,/^$mark_e/d" "$CONF"
{ echo "$mark_b (~/homelab/tv-media/install.sh)"
  for s in Films:movies Series:tv; do
    printf '[%s]\n    path = %s\n    read only = yes\n    browseable = yes\n    valid users = koditv\n    hosts allow = %s 127.0.0.1\n' "${s%%:*}" "$MEDIA/${s##*:}" "$TV"
  done
  echo "$mark_e"; } >> "$CONF"
testparm -s "$CONF" >/dev/null 2>&1 || { cp "$CONF.before-tv-media" "$CONF"; echo "Samba config was not valid; put the old one back."; exit 1; }
systemctl reload smb; sleep 1

ok=1
for s in Films Series; do
  n=$(smbclient "//127.0.0.1/$s" -A <(printf 'username=koditv\npassword=%s\n' "$PW") -c ls 2>/dev/null | grep -c ' D ' || true)
  echo "$s: $n folders readable"; [ "$n" -gt 2 ] || ok=0
done
[ $ok = 1 ] && echo "ALL DONE: tell Claude it worked." || echo "PROBLEM: paste this output to Claude."
