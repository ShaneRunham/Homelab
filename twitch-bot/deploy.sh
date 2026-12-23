#!/bin/bash
# Ship the Twitch bot code to OVH and restart it. Never touches tokens.json, .env, mode.txt, commands.json (they live on OVH).
set -e
cd "$(dirname "$0")"
K=~/.ssh/dpgs_vps_ed25519; H=ubuntu@203.0.113.10
rsync -a -e "ssh -i $K" bot.py core.py auth.py $H:twitch-bot/
ssh -i $K $H 'systemctl --user restart twitch-bot && sleep 3 && systemctl --user is-active twitch-bot'
