#!/usr/bin/env bash
# Daily snapshot of important home folders to /mnt/storage. Unchanged files are hard-linked between snapshots.
set -euo pipefail

HOME_DIR=/home/shanerunham
DEST=/mnt/storage/backups/fedora
KEEP=14
ALERTS="$HOME_DIR/homelab/alerts.env"
SOURCES=(
  homelab
  Documents
  Music
  Pictures
  Videos
  Desktop
  CLAUDE.md
  .config/fish
  .claude/projects/-home-shanerunham/memory
  .local/bin            # govee, phone-cam, jarvis and friends
  .config/systemd/user  # the user services (homelab-bot, inspect-bot, git-autocommit...)
  .config/sunshine      # Sunshine's apps.json and covers
  .var/app/org.ppsspp.PPSSPP/config/ppsspp/PSP  # PSP saves, save states, cheats (synced with the tablet; added 2026-11-13)
  .ssh                  # webOS / LG TV keys (added 2026-11-12)
  .claude/settings.json .claude/CLAUDE.md .claude/skills  # Claude Code settings and skills, not the chat transcripts
)
# Things that can be rebuilt, left out of the copy.
EXCLUDES=(--exclude=node_modules/)

[ -r "$ALERTS" ] && . "$ALERTS"
# Failures DM Shane on Discord (Uptime Kuma, which got the old reports, was removed 2026-12-10); success stays quiet.
push() {
  [ "$1" = down ] && python3 /home/shanerunham/homelab/discord-bot/ping_shane.py "$(hostname): $2" >/dev/null 2>&1
  return 0
}
trap 'push down "Backup failed at line $LINENO"' ERR

mountpoint -q /mnt/storage || { echo "/mnt/storage is not mounted" >&2; push down "/mnt/storage is not mounted"; exit 1; }
mkdir -p "$DEST"

partial="$DEST/.in-progress"
rm -rf "$partial"

link=()
[ -d "$DEST/latest" ] && link=(--link-dest="$DEST/latest")

cd "$HOME_DIR"
rsync -aHAXR --delete "${EXCLUDES[@]}" "${link[@]}" "${SOURCES[@]}" "$partial/"

snapshot="$DEST/$(date +%F_%H%M%S)"
mv "$partial" "$snapshot"
ln -sfn "$snapshot" "$DEST/latest"

find "$DEST" -mindepth 1 -maxdepth 1 -type d -name '20*' | sort | head -n "-$KEEP" | xargs -r rm -rf

echo "Backup finished: $snapshot"
push up "Backup finished: $(basename "$snapshot")"
