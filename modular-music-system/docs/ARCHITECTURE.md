# Architecture & Design Notes

This explains *why* the system is built the way it is — the constraints, the
trade-offs, and how the pieces fit.

## Design constraints (and how each is met)

| Requirement | Constraint that complicates it | Solution |
|-------------|-------------------------------|----------|
| "Goes through Spotify" | Streaming needs internet; offline files are DRM-locked to the official app | **Hybrid**: `go-librespot` for live Spotify (online) + `spotdl`→`mpd` for offline files |
| "Require no internet" | Spotify can't play offline | Music is **downloaded as plain mp3** while online, then plays via MPD with zero connectivity |
| "Download music" | Need a download pipeline | `spotdl` reads Spotify metadata and grabs matching audio; managed by a background queue |
| "Only the three devices — no Mac" | Native iOS apps need Xcode/macOS to build & sign | Remote is a **web app** the RT serves; iPhones use **Safari → Add to Home Screen** (fullscreen, icon, zero install) |
| "No Wi-Fi adapter" | RT has a single built-in radio; can't be AP + client at once | **`netmode.py` + `netmode.sh`** flip the one radio between **hotspot** and **online** on demand |
| "iPhones are remotes" | iPhone 5s stuck on iOS 12 (Safari 12) | Remote web app written ES5-safe with WebSocket→REST fallback |
| "Audio out the AUX port" | Two players want the sound card | **ALSA dmix** shared mixer → headphone jack |
| "Main RT has all controls; iPhones simple" | — | Same API; the **main UI** exposes everything, the **remote** exposes only transport+volume |
| "Volume / pause / play on phones" | Volume must be consistent across sources | Volume is the **global ALSA master**, not per-player |

## Component responsibilities

### `server/` — the brain (FastAPI, async)

- **`main.py`** — HTTP REST + a `/ws` WebSocket. Serves the main UI as static
  files. Broadcasts unified state to every connected client ~1×/sec.
- **`manager.py`** — `PlayerManager`. Owns both backends and decides which is
  "active". Routes transport commands to the active one. Volume is always global.
- **`players/local_mpd.py`** — offline backend. Wraps `python-mpd2`; every call
  uses a short-lived connection in a worker thread so the event loop never
  blocks (important on a slow Tegra CPU).
- **`players/spotify_librespot.py`** — online backend. Talks to go-librespot's
  HTTP control API.
- **`audio.py`** — `amixer` wrapper for global volume / mute.
- **`downloader.py`** — async `spotdl` subprocess queue with live progress; on
  completion it triggers an MPD library rescan.
- **`connectivity.py`** — TCP-probes Spotify's API to know if we're really online
  (the hotspot interface is always "up", so we can't just check the link).
- **`netmode.py`** — flips the single built-in radio between **hotspot** and
  **online** by calling `deploy/netmode.sh` via passwordless sudo. Saves known
  Wi-Fi credentials so "go online" is one tap after the first time.

### Source-selection logic

```
preferred == "local"            -> MPD
preferred == "spotify" & online -> go-librespot   (else MPD)
preferred == "auto":
    online AND spotify is actively playing -> go-librespot
    otherwise                              -> MPD
```

This means: if you start casting Spotify, the system follows it; if the internet
drops or you stop Spotify, it transparently returns to local files.

### `main-ui/` — the RT touchscreen

Vanilla HTML/CSS/JS (no build step, runs on a low-power browser). Connects via
WebSocket with a REST polling fallback. Holds the **full** feature set: library,
downloads, source switching, the **Hotspot⇄Online network toggle**, settings.

### `remote-ui/` — the phones (web app, served by the RT at `/remote/`)

Plain HTML/CSS/JS written **ES5-safe for Safari 12** (the iPhone 5s ceiling):
no optional chaining, no async/await, `XMLHttpRequest` for REST. One screen: art,
title/artist, scrubber, prev/play/next, volume+mute, connection dot, and a
settings sheet to set the host.

- Uses a **WebSocket** for instant updates and **falls back to 1-second REST
  polling** automatically if the socket isn't available.
- Ships a **web app manifest + Apple meta tags** so **Add to Home Screen** gives
  it a real icon and fullscreen, standalone behavior — no Mac, no App Store.
- Defaults to talking to the **same origin that served it**, so opening
  `http://music.local:8000/remote/` just works with zero configuration.

### `deploy/` — postmarketOS glue

- **OpenRC** init scripts (not systemd — pmOS is Alpine-based).
- `asound.conf` dmix so both audio sources share the jack.
- `setup-hotspot.sh` builds a `hostapd`+`dnsmasq` access point on the **built-in**
  Wi-Fi so the remotes have something to join with no internet.
- `netmode.sh` flips that **single radio** between hotspot and online (joining a
  real network via `wpa_supplicant` + DHCP), invoked by the server through a
  locked-down sudoers rule.

## Network topology

**Hotspot mode (normal):**

```
iPhone 5s ─┐
           ├── Wi-Fi hotspot (hostapd, 172.16.42.0/24) ── Surface RT (172.16.42.1)
iPhone 5s ─┘   (built-in radio as AP)                        ├ :8000  FastAPI: main UI + /remote/ + API + WS
                                                             ├ :6600  MPD (localhost only)
                                                             └ :3678  go-librespot API (localhost only)
```

**Online mode (temporary, for downloads / live Spotify):**

```
Home Wi-Fi router ── Surface RT (DHCP client on the SAME built-in radio) ── internet
   (hotspot is down; the iPhones disconnect until you switch back)
```

Only port **8000** is exposed to clients; MPD and go-librespot stay bound to
`127.0.0.1`. Because there's one radio, the two topologies are mutually
exclusive — `netmode` switches between them.

## Why these specific tools

- **go-librespot** over classic `librespot`: it ships a first-class HTTP +
  WebSocket control API, so the manager can drive it and read now-playing state
  cleanly.
- **MPD** for offline: rock-solid, tiny footprint, great for a low-power device,
  and it natively does playlists, library scans, repeat/shuffle.
- **spotdl** for downloads: takes Spotify links directly, preserving the
  "everything is a Spotify link" UX while producing portable files.
- **ALSA dmix** for mixing + a single **hardware mixer** for volume: guarantees
  the iPhone volume == the actual AUX output, regardless of source.

## Extending it

- **More remotes**: any device on the hotspot can open `/remote/` (simple) or `/`
  (full controller) in a browser — the system is already multi-client. Add a
  third phone, a tablet, whatever; nothing to install.
- **Playlists on the remote**: the API already exposes `/api/playlists` and
  `/api/library/*`; add a list screen to the remote web app if desired.
- **Album art for local files**: serve embedded art from MPD via a small
  `/api/art?uri=` endpoint and point `artwork_url` at it.
- **Physical buttons / rotary encoder** on the RT GPIO could call the same API.
- **Scheduled auto-online**: a cron-style job could flip to online nightly,
  sync new downloads, and flip back — fully unattended.
