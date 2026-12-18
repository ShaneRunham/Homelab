# 🏠 Homelab

My home server setup: one Fedora PC running my own Git server, two Discord bots and the scripts that keep the PC
healthy. It backs itself up every night and checks its own disks.

It used to run a smart home, a media server, a radio station and a TV home screen too; I cut it back in December 2026
to the parts I actually use.

**Contents:** [What runs on it](#what-runs-on-it) · [Looking after itself](#looking-after-itself) · [Folders](#folders)

## What runs on it

| | |
|---|---|
| **Forgejo + runner** | My own Git server (Docker Compose); every push runs the checks in `.forgejo/workflows` (tests, compose, shellcheck) |
| **Hideout Bot** | My personal Discord bot: Claude, notes, reminders, files: [Hideout-Bot](https://github.com/ShaneRunham/Hideout-Bot) |
| **DPGS Bot** | A Discord bot for a Roblox community server I help run: [DPGS-Bot](https://github.com/ShaneRunham/DPGS-Bot) |
| **Sunshine** | Streams PC games to other screens with Moonlight |
| **Small services** | `syncthing` (PSP saves with the tablet), `ps3-backup` (PS3 save backups over the network) |

Everything binds to `127.0.0.1` and is reached over Tailscale with HTTPS.

## Looking after itself

- **Backups:** nightly btrfs snapshots to a mirrored pair of drives, 14 kept (`backup`); monthly scrubs (`scrub`); SMART checks with a Discord warning when a drive starts failing (`hardening`)
- **Updates:** container images daily; Fedora updates offline at the next reboot, each with a snapshot to boot back into (`update`, `update-snapshot`)
- **Health:** `doctor` checks everything in one go
- **Kernel:** keeps a known-good kernel as the default (`kernel`)
- **Git:** every change is committed automatically and scanned for secrets first (`git-autocommit`); each commit also refreshes these public copies

## Folders

| | |
|---|---|
| `compose.yaml` | The containers (Forgejo and its runner) |
| `backup`, `scrub`, `hardening`, `update`, `update-snapshot`, `kernel` | Keeping the PC healthy |
| `doctor` | Health check |
| `git-autocommit`, `tools` | Automatic commits and the public mirrors |
| `ps3-backup` | PS3 save backups |
| `.forgejo/workflows` | The checks every push runs on my Git server |

> A cleaned copy of my private repo, updated automatically: personal details are swapped for placeholders. It's
> built for my PC, so expect to adapt paths and names.
