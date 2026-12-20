# Gemini handover log
Changes and incidents while Claude Code was out of allowance (from Sat 19 Dec 2026). Newest at the bottom.


## 2026-12-19 05:43 UTC — Onboarding & pre-launch health check (no changes)
- **What was checked:** Read `inspect-bot/README.md`, `dpgs-vps/README.md`, `dpgs-deploy/SKILL.md`, `HQ-HANDOFF.md`, `HQ-REBUILD-PLAN.md`, `hq/DESIGN.md`, `hq_golive.py`, and memory files (`MEMORY.md`, `dpgs-vps-move.md`, `dpgs-hq-app.md`, `dpgs-plate-launches.md`, `dpgs-channel-layout.md`). Passed Shane's 4 test questions and rules check.
- **Live baseline (read-only, 05:24 GMT):** On OVH (`203.0.113.10`), `inspect-bot` and `dpgs-tunnel` are both `active` with no errors/tracebacks in the previous hour. `https://dpgs.uk/` returned `200` and `https://status.dpgs.uk/` returned `200`. Timers armed: `dpgs-prelaunch-backup.timer` (Sat 19 Dec 18:30 GMT) and `hq-golive.timer` (Sat 19 Dec 19:00 GMT).
- **What changed:** Nothing on OVH, Oracle, PC services, or code. Deployed: no.
- **Unfinished / notes:** Standing by for launch tonight (freeze 18:30–19:30 UK). Follow-ups left for Claude after Tue 22 Dec 18:00: none yet.

## 2026-12-19 06:08 UTC — Post-launch backlog ideas noted for Claude (no changes)
- **What was logged:** Ideas from a read-only architecture/feature review for Claude to consider after Tue 22 Dec 18:00 (not built; no code touched):
  - **1.1** Post-launch cleanup of `HQ_VIEW_AS`, one-off launch timers (`hq-stafftest.*`, `hq-golive.*`), and `hq_look` branches.
  - **1.2** Persist in-memory cooldowns (e.g. 7-day staff nudge cooldown) via `safefile.py`.
  - **1.3** Cloudflare edge-cache versioned plate images (`/plate/<id>.png?v=<hash>`) if Shane approves public-by-link URLs.
  - **1.4** Retire legacy v1 HTML/CSS/JS in `hqweb.py`, dead `hq/next/src/motion.css`, and global `look.css` class clashes.
  - **1.5** Local thumbnail cache and letterbox trimming for `#media` Clips (capped to newest 24).
  - **2.1** In-app Notification Inbox (build first after launch).
  - **2.2** Voice session join-time tracking ("in voice for Xh") on `on_voice_state_update` + `on_ready`.
  - **3.2** Scheduled `restore.py` dry-run layout drift detector (DM Shane on unexpected permission/overwrite drift).
  - **3.3** Local headless regression runner for `hq/next` (`tools/hq-checks/`) at 375px & 1440px before deploy.
  - **3.4** Failover & backup integrity watchdog on Oracle Micro (`restic` age, `ovh-guard.sh` lock reachability, `status.dpgs.uk`).
- **What changed:** Appended this backlog note to `GEMINI-LOG.md` only. Deployed: no.


## 2026-12-19 08:32 UTC — Standby & launch readiness check (no changes)
- **What was checked:** Read `GEMINI-LOG.md`, `dpgs-deploy/SKILL.md`, `dpgs-vps/README.md`, and `inspect-bot/README.md`; confirmed backup role for Claude Code and readiness for tonight's 19:00 UK DPGS HQ launch (18:30–19:30 freeze).
- **What changed:** Nothing on OVH, Oracle, PC services, or code. Appended this entry to `GEMINI-LOG.md` only. Deployed: no.
- **Unfinished / notes:** Claude Code usage credits (8.51 remaining) and Antigravity quota (40% remaining) are both available for tonight's launch.

## 2026-12-19 16:33 UTC — Claude: stats timers paused before launch
- Bot stalling (27 heartbeat/lag warnings today), load 5-7. Stopped `dpgs-stats.timer` (OVH) and `dpgs-pc-stats.timer` (PC); load fell to under 2, no new stalls. No code change or restart.
- After the rush: `systemctl --user start dpgs-stats.timer` (on OVH) and `... start dpgs-pc-stats.timer` (PC). Until then the Servers page is stale and the low disk/memory alerts are blind.
- Tue 22: make both stats jobs reuse their SSH connection (ControlPersist dies with the oneshot service), run less often.

## 2026-12-19 17:05 UTC — Claude: MAIN SERVER MOVED BACK TO THE PC (OVH CPU steal to 81%, site 502)
- Shane OK. rollback-to-pc.sh: PC runs inspect-bot, dpgs-tunnel, hq-golive (19:00), backup timers; OVH bot+tunnel disabled. Ticket CS17415349.
- PC `dpgs-pc-standby.timer` and `dpgs-pc-stats.timer` must stay OFF (standby would copy old OVH data over live data).
- `inspect-bot/hqweb.py` and `hqv2.py` are left uncommitted ON PURPOSE: they are the server versions (no deep-link/Share Card change), so the 19:00 restart runs what was tested. Do not `git restore` before the launch.
- Do not restart or update the PC. To go back: dpgs-vps/cutover-to-ovh.sh (read it first).
- 17:32: status page still said Main/Canada (rollback script writes no `~/pc-standby` lock on Oracle). Added transient timer `dpgs-pc-lock` on the PC to refresh it. BEFORE moving back to OVH: `systemctl --user stop dpgs-pc-lock.timer` and `rm ~/pc-standby` on Oracle, or OVH refuses to start. A PC reboot removes the timer.

## 2026-12-19 19:10 UTC — LAUNCH DONE (from the PC)
- hq-golive stuck: site_ready() used the default Python User-Agent, Cloudflare answered 403. Claude stopped the job and ran its remaining steps by hand; launch post 000000000000000000 sent ~19:08, Shane got the live DM.
- To tidy (Tue 22): move back to OVH or new VPS (stop dpgs-pc-lock.timer, rm ~/pc-standby on Oracle first); then `git restore inspect-bot/hqv2.py inspect-bot/hqweb.py` and decide on the deep-link/Share Card deploy; re-enable dpgs-pc-standby/pc-stats timers only once OVH (or new server) is main; check other dpgs.uk checks send a User-Agent.
- Note: the 03:20 nightly commit will commit the server versions of hqv2.py/hqweb.py. To get the deep-link/Share Card code back afterwards: `git checkout 90215c7 -- inspect-bot/hqv2.py inspect-bot/hqweb.py` (not `git restore`).
- `dpgs-ovh-speed` transient timer (PC, 10 min) runs dpgs-vps/ovh-speed-watch.py: DMs Shane after 1 h of good OVH readings; log ~/.local/state/dpgs-ovh-speed.log. Gone after a PC reboot.
- 20 Dec 03:00: transient timer `dpgs-move-back` (dpgs-vps/move-back-3am.py, Shane asked) moves DPGS back to OVH if the last hour of readings is all <2.5 s and <10% steal; rolls back if it fails; DMs Shane either way.
- Tue 22: set up the new Contabo Cloud VPS 4 (4 vCPU/8 GB, 1-month, bought 19 Dec if Shane went ahead); test steal at busy times before any cutover; decide cancel/keep that week (4 weeks notice in their terms; 14-day withdrawal).
- Contabo bought 19 Dec 22:4x: Cloud VPS 4, IPv4 169.58.51.84, EU, Ubuntu 24.04. Not set up yet (no hardening).
- 19 Dec 23:00: Contabo 169.58.51.84 secured (root key login with dpgs_vps_ed25519, passwords off, ufw 22 only). Idle CPU test 1.16 s. Still to do Tue: VNC off (panel failed), updates, non-root user, setup + load test.
- 19 Dec 23:1x: setup-ovh.sh run on Contabo 169.58.51.84 (user ubuntu): code, data copy, venv, units installed, nothing enabled. 303 tests, 4 errors, same 4 on the PC (test_safe_next: PC code lacks the deep-link change; 3 plate tests to look at). Before any cutover: re-copy data, ovh-guard drop-in, ovh-ip + standby-watch.py IP, load test.
- Contabo: outside APIs reachable (Roblox, LRCLIB, Google translate, Discord CDN; blox.link/scdn answered, needs key/path), reboot OK. `bench.timer` on it logs cpu/steal/disk every 10 min to ~/bench.log: READ on Tue 22 and decide keep/cancel; disable the timer after.
- Contabo `contabo-reminder.timer` (on that server) DMs Shane the speed log + keep/cancel on Mon 21 Dec 18:00; cancel deadline is that day. Script: dpgs-vps/contabo-report.py.
- 20 Dec 01:4x: Shane called off the 3am move-back (dpgs-move-back + dpgs-ovh-speed timers stopped). PC stays MAIN, Oracle Micro first backup. OVH idle, still billed (ticket CS17415349). Contabo trial decision Mon 21 Dec.
