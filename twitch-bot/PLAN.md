# DPGS Twitch bot, version 1 (plan, 23 Dec 2026)

Paper only: nothing here is built or running. Shane picks it up with "go". Channel: `shanerunhamofficial` (shown as TopDog69).

## Where it runs and why
**Decided 23 Dec (Shane): runs on the PC.** A relay through OVH was considered and rejected (adds delay and a failure point; only worth it once multistreaming). Moving it to a server later is possible: it is one Python service.

On the **PC**, as a user service (`dpgs-twitch-bot`). Everything it touches during a stream is on the PC anyway: OBS (websocket 4455),
Brave/Apple Music (the remote on 127.0.0.1:5406), `~/obs-dpgs/nowplaying.js`. It only needs to be alive while Shane streams.
Contabo keeps the DPGS bot and the live data; the PC pulls a read-only copy (below). Twitch EventSub over **websocket**, so no public URL or tunnel.
Code in `~/homelab/twitch-bot/` (git, in the nightly commit). Secrets only in `.env` there (gitignored), never in chat or git.

## What v1 does
| Feature | How |
|---|---|
| Custom commands + timers | `commands.json` (`!discord`, `!socials`, `!schedule`...), mods add/edit from chat (`!addcom`, `!editcom`, `!delcom`), timers every N minutes only while live and chat is active |
| `!uptime`, `!followage` | Twitch Helix API (app token we already have) |
| `!song` | reads `nowplaying.js` (same source as the OBS card) |
| `!sr <words>` song requests | searches **Shane's Apple Music library** through new endpoints on the Apple Music remote (`/api/search`, `/api/queue` -> MusicKit `playLater`). Limits: 1 pending per viewer, 60 s cooldown, queue max 10, `!skip` for mods. Mods/Shane can set `!sr off` |
| `!rank` | for a viewer who linked with `/stream link`: DPGS level + badge from a read-only copy of `levels.json` + `twitchlinks.json` pulled from Contabo every minute (rsync). Not linked: "link your Twitch in the DPGS Discord with /stream link" |
| `!shoutout <name>` | mods; posts the name and their last game (Helix) |
| Alerts into OBS | follow / sub / raid from EventSub -> writes `alerts.js` queue; `alert.html` changes to poll it (same script-tag trick as Now Playing; today it needs a reload per alert) |
| Basic moderation | link filter (permit by mods, `!permit`), caps and repeat-spam filter, banned-word list; timeouts only, never bans |

Not in v1 (decide after): Claude `!ask`, channel-point redeems, loyalty points / XP from chat, clip auto-poster to Discord, polls/predictions.

## One-time setup (what Shane has to do, I can't)
1. **Bot account:** create a second Twitch account (e.g. `DPGSBot`), verify its email and phone (Twitch needs it to chat freely).
2. **Make it a mod** in his channel: type `/mod DPGSBot` in his chat.
3. **Twitch app redirect URL:** dev.twitch.tv/console > the app > OAuth Redirect URLs: add `http://localhost:3000`.
4. **Authorise twice** with a link I give him (code flow, runs on the PC): once logged in as DPGSBot (scopes `chat:read chat:edit`), once as himself (broadcaster: `moderator:read:followers channel:read:subscriptions channel:moderate`). Tokens land in `.env` on the PC; he never pastes them.

## Safety and house rules
- **Public chat = member-visible.** Test only in his own channel, first with the bot in **`shane` mode** (replies only to Shane and mods, silent to viewers), then `on` only on his explicit go, like every DPGS feature.
- Obey Twitch's limits: 20 messages per 30 s (100 for a mod bot); the bot self-throttles to 15.
- Never log chat to disk beyond the last 200 lines; no reading/storing viewers' personal data; `!rank` shows only public DPGS info.
- **Music copyright (heads up, applies with or without the bot):** playing Apple Music on stream is fine live but Twitch **mutes VOD sections or issues DMCA strikes** for copyrighted music, and clips get muted. Song requests make this more likely. Options: don't save VODs on music streams, or use royalty-free music for anything recorded.
- Bot token and secret never printed, never in git; `.env` 600.

## Build order (each step verified before the next)
1. Skeleton: IRC connect as DPGSBot, `!ping`, `shane` mode switch, unit tests for the command parser and the throttle. -> verify: `!ping` answers Shane in his chat, not a viewer.
2. Commands/timers + `!uptime/!followage` + `!song`. -> verify against live channel with the Twitch app token.
3. Data pull from Contabo + `!rank`. -> verify with Shane's linked account and an unlinked test name.
4. EventSub websocket + alerts queue + `alert.html` change. -> verify with Twitch's CLI-free test: `alert.html?demo=1` plus a real follow from a second account.
5. Apple Music remote endpoints + `!sr` and the limits. -> verify queue add/skip against the real library with the Brave window open.
6. Moderation filters last (highest risk of annoying people), `shane` mode first.
7. systemd user unit, README, memory note, commit. Go-live only on Shane's go.

Rough effort: steps 1-3 about half a day, 4-5 about another half, 6-7 an hour or two. Each step ends in something he can try on stream.

## Risks
- Twitch IRC auth changes or token expiry: the bot refreshes tokens itself and DMs Shane if refresh fails.
- MusicKit `playLater` or library search behaves differently from the docs: step 5 might need a fallback (queue via simulated "play next" in the page).
- The PC being off: no bot, which is fine (only needed while streaming).
- `alert.html` change touches the live stream scene: change it in a copy, show the preview, then swap, as with the other overlays.

## Needs from Shane to start
The bot account name, the redirect-URL change, and the two authorisation clicks (steps 1-4 above). Everything else is mine.


## Update 23 Dec (Shane's final decision): runs on OVH, not the PC
- Bot runs on OVH (`~/twitch-bot`, user service `twitch-bot`, venv, `.env` with only the Twitch client id/secret, `tokens.json` 600). Works with the PC off.
- OVH owns `tokens.json` (refresh tokens rotate); the PC copy was deleted. Re-run `auth.py` on the PC only to re-authorise, then ship the new file.
- Deploy: `./deploy.sh` (code only). Mode: `ssh ... 'echo on > ~/twitch-bot/mode.txt'` (off|shane|on, read per message). Commands data: `commands.json` on OVH.
- PC pushes `~/obs-dpgs/nowplaying.js` every 5 s (`np-push.sh`, user service `twitch-np-push`); `!song` says nothing's playing if it's older than 30 s.
- Built (step 2): !help/!commands, !uptime, !song, !addcom/!editcom/!delcom, seeded !discord and !socials. Live in shane mode.
