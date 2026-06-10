# 🎵 Modular Music System

A self-contained music system that needs **only three devices**:

- **1× Surface RT** running **postmarketOS** — the brain. Holds all the music,
  the download controls, and plays audio out its **headphone / AUX jack**.
- **2× iPhone 5s** — wireless remotes (play / pause / skip / volume / scrub).

**No Wi-Fi dongle. No Mac. No App Store.** This PC is only used once to flash and
configure the RT. After that it's just the RT and the two phones.

```
                       ┌─────────────────────────────────────────┐
                       │           SURFACE RT (postmarketOS)       │
                       │      (its ONE built-in Wi-Fi radio)       │
   iPhone 5s ───┐      │                                           │
   (Safari web  │      │   ┌───────────────┐   ┌──────────────┐    │
    app remote) ├─Wi-Fi────┤  FastAPI server│◄──┤   Main UI    │   │
                │ hotspot│  │  REST + WS      │   │ (touchscreen)│   │
   iPhone 5s ───┘      │   └───────┬─────────┘   └──────────────┘   │
   (Safari web         │           │  routes to active source       │
    app remote)        │   ┌───────┴───────┐                        │
                       │ ONLINE          OFFLINE                     │
                       │ go-librespot     MPD (local mp3s)           │
                       │ (real Spotify)   (downloaded via spotdl)    │
                       │   └──────┬────────┘                         │
                       │     ALSA dmix → AUX jack  (global volume)   │
                       └─────────────────────────────────────────┘
```

## How the phones become remotes (no Mac, no App Store)

The RT serves a **remote web app**. On each iPhone:

1. Join the **ModularMusic** Wi-Fi (the RT's hotspot).
2. Open Safari to **`http://music.local:8000/remote/`**.
3. **Share → Add to Home Screen.**

Now it's a fullscreen app with its own icon — no Xcode, no signing, no 7-day
expiry, nothing to install from a computer. Works on the iPhone 5s's Safari 12.

## The one radio: Hotspot ⇄ Online

The Surface RT has a **single built-in Wi-Fi**, so it can't be the phones'
hotspot *and* be on the internet at the same time. The system handles this with
a one-tap toggle in the main UI:

| Mode | What it does | Remotes? | Internet? |
|------|--------------|----------|-----------|
| **Hotspot** (normal) | RT is the access point the iPhones join | ✅ connected | ❌ |
| **Online** | RT briefly joins your home Wi-Fi to grab downloads / live Spotify | ⛔ dropped | ✅ |

Everyday use is **Hotspot**. When you want new music, flip to **Online**,
download, then flip back. **Downloaded music plays in either mode** — playback
never needs the internet.

## The "Spotify + no internet" reality

Spotify streaming legally requires internet, and Spotify's own offline files are
DRM-locked to the official app (which can't run on postmarketOS/ARM). So:

| Mode | Backend | Needs internet? | What it is |
|------|---------|-----------------|------------|
| **Offline** | **MPD** | ❌ No | Real `.mp3`s downloaded from your Spotify links via **spotdl**. The "no internet" path. |
| **Online** | **go-librespot** | ✅ Yes | Turns the RT into a real **Spotify Connect** speaker (Premium). Optional. |

## Repository layout

```
modular-music-system/
├── setup.sh             # ⭐ ONE command — installs & starts the whole system
├── server/              # The brain — FastAPI control server (runs on the RT)
│   ├── app/
│   │   ├── main.py          # REST + WebSocket API, serves both UIs
│   │   ├── manager.py       # unifies both backends, source selection
│   │   ├── netmode.py       # single-radio hotspot<->online switching
│   │   ├── audio.py         # global ALSA volume / mute
│   │   ├── downloader.py    # spotdl download queue
│   │   ├── connectivity.py  # online/offline detection
│   │   ├── config.py        # all host-specific settings
│   │   └── players/         # MPD (offline) + go-librespot (online) backends
│   └── requirements.txt
├── main-ui/             # RT touchscreen UI (library, downloads, mode toggle)
├── remote-ui/           # Phone remote web app (Add to Home Screen on iPhones)
├── deploy/              # postmarketOS: install, hotspot, netmode, OpenRC, ALSA
│   ├── install.sh
│   ├── setup-hotspot.sh
│   ├── netmode.sh           # the single-radio switcher (run via sudo)
│   ├── openrc/{mms-server, go-librespot}
│   └── configs/{mpd.conf, go-librespot.yml, asound.conf}
└── docs/                # SETUP.md, ARCHITECTURE.md, screenshots
```

## Quick start — ONE command

Flash postmarketOS to the Surface RT, then on the RT run the single all-in-one
setup command:

```sh
git clone <this repo> && cd modular-music-system
sudo sh setup.sh
```

That one command does **everything**: installs all packages, creates the music
user, configures audio to the AUX jack, installs the server + spotdl, registers
all services, brings up the **ModularMusic** Wi-Fi hotspot, optionally wires up
live Spotify, then starts it all and verifies it's running.

Customize without editing anything, e.g.:

```sh
sudo AP_SSID="MyMusic" AP_PASS="supersecret" WITH_SPOTIFY=yes sh setup.sh
```

Then on each iPhone 5s: join the Wi-Fi → Safari →
`http://music.local:8000/remote/` → **Add to Home Screen**. Done — three
devices, no internet required to play.

> Prefer to run the stages by hand? The individual scripts in `deploy/` still
> exist (`install.sh`, `setup-hotspot.sh`, `netmode.sh`) — `setup.sh` just
> orchestrates them into one.

Full details: **[docs/SETUP.md](docs/SETUP.md)** ·
Design notes: **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**
