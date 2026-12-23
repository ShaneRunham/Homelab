#!/bin/bash
# Push ~/obs-dpgs/nowplaying.js to the OVH bot every 5 s (outbound ssh only). If the PC is off, pushes stop and the bot treats the data as stale.
K=~/.ssh/dpgs_vps_ed25519
O="-i $K -o BatchMode=yes -o ControlMaster=auto -o ControlPath=/tmp/np-push-%C -o ControlPersist=60 -o ConnectTimeout=10"
while true; do
  [ -f ~/obs-dpgs/nowplaying.js ] && ssh $O ubuntu@203.0.113.10 'cat > twitch-bot/np.tmp && mv twitch-bot/np.tmp twitch-bot/np.js' < ~/obs-dpgs/nowplaying.js
  sleep 5
done
