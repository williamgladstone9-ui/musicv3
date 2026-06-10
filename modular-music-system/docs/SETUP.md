# Setup Guide

Build the Modular Music System with **just three devices**: the Surface RT and
two iPhone 5s. This PC is only used to flash/configure the RT — after that it's
out of the loop. **No Mac, no Wi-Fi dongle, no App Store.**

---

## 0. What you need

- **Surface RT** with **postmarketOS** installed (Alpine-based, **OpenRC**).
- **2× iPhone 5s** (iOS 12.x — totally fine, the remote runs in Safari).
- A **3.5 mm AUX cable** from the RT's headphone jack to your speakers/amp.
- This PC, used once to flash pmOS and run the installer over SSH/console.

> The RT's **built-in Wi-Fi** is used for everything — no USB adapter. It must
> support **AP mode**; postmarketOS's driver for the RT does. Check with
> `iw list` → "Supported interface modes" should list **AP**.

---

## 1. Install on the RT — the one command

From a root shell on the RT (over SSH or the console):

```sh
git clone <this repo> /home/music/modular-music-system
cd /home/music/modular-music-system
sudo sh setup.sh
```

**That's the whole install.** `setup.sh` runs all eight stages end to end:
packages → music user → audio (auto-detects the headphone card and mixer) →
Python server + spotdl → services + network switcher → Wi-Fi hotspot → optional
Spotify → start & health-check. It prints a ✅ when everything is verified
running, and tells you exactly what to do on the phones.

Customize via environment variables (no file editing):

```sh
sudo AP_SSID="MyMusic" AP_PASS="supersecret" WITH_SPOTIFY=yes sh setup.sh
```

| Variable | Default | Meaning |
|----------|---------|---------|
| `AP_SSID` | `ModularMusic` | hotspot network name |
| `AP_PASS` | `musicbox123` | hotspot password (**change it**) |
| `AP_IFACE` | `wlan0` | Wi-Fi interface |
| `ALSA_MIXER` | auto-detect | volume control name |
| `WITH_SPOTIFY` | ask | `yes`/`no` live streaming |

> **Want to run the stages individually instead?** The steps below (2–3) and the
> scripts in `deploy/` (`install.sh`, `setup-hotspot.sh`) still work standalone;
> `setup.sh` just chains them together with auto-detection and verification. If
> you used `setup.sh`, you can **skip to Step 4 (the iPhones)**.

### What the one command installs

`mpd`, `alsa-utils`, `python3`, `ffmpeg`, `hostapd`, `dnsmasq`, `wpa_supplicant`,
`sudo`, `iw`; creates the `music` user + library; sets up the shared ALSA output;
builds the Python venv with **spotdl**; installs the OpenRC services; the
**single-radio network switcher** (with a locked-down sudo rule); and the Wi-Fi
hotspot.

### Optional: live Spotify streaming

If you want real Spotify (Premium) when online, download the `go-librespot`
binary for 32-bit ARM (`armv6`) from
<https://github.com/devgianlu/go-librespot/releases>, then:

```sh
cp go-librespot /usr/local/bin/go-librespot
chmod +x /usr/local/bin/go-librespot
rc-service go-librespot restart
```

This is **optional** — the system works fully with downloaded files alone.

---

## 2. Audio → AUX jack

```sh
aplay -l                      # find the card/device for "Headphone"
```

If the headphone jack isn't `card 0, device 0`, edit `/etc/asound.conf`
(`slave.pcm "hw:X,Y"`) and the `ctl.!default` card to match.

Set the starting level (this is the **global** volume the iPhones control):

```sh
amixer -c 0 set Master unmute 60%
amixer -c 0 set Headphone unmute 60%
alsactl store
speaker-test -c2 -twav         # confirm sound on the AUX out
```

> If there's no "Master", use the name from `amixer scontrols` (e.g. `PCM` or
> `Headphone`) and set `MMS_ALSA_MIXER` in `/etc/init.d/mms-server`.

---

## 3. Turn the RT into the hotspot

```sh
sh deploy/setup-hotspot.sh
```

Defaults (edit the top of the script first!):

- **SSID:** `ModularMusic`
- **Password:** `musicbox123`  ← **change this**
- **RT address:** `172.16.42.1`, also reachable as `http://music.local:8000`

The phones join this network and talk only to the RT — no internet involved.

---

## 4. Set up the two iPhones (no computer needed)

On **each** iPhone 5s:

1. **Settings → Wi-Fi →** join **ModularMusic** (the password you set).
2. Open **Safari** to **`http://music.local:8000/remote/`**
   (or `http://172.16.42.1:8000/remote/` if `.local` is flaky).
3. Tap the **Share** button → **Add to Home Screen** → **Add**.
4. Launch it from the new **Music Remote** icon — it opens fullscreen, like a
   native app, showing the live track with play/pause, skip, scrub, volume+mute.

Both phones stay in sync (live WebSocket, with REST polling fallback for the
iPhone 5s's older Safari). If a phone can't find the box, tap the **⚙** and enter
the host/port.

---

## 5. Getting music onto the RT

Open the **main control UI** on the RT's screen: `http://localhost:8000`.

### Download from Spotify (needs internet briefly)

1. Go to the **Downloads** tab → click **Go online** (top banner or the sidebar
   **Network → Online** toggle). The RT leaves hotspot mode and joins your home
   Wi-Fi. The **first time**, it asks for your Wi-Fi name + password (saved for
   next time). *The phone remotes drop while online — that's expected.*
2. Paste a Spotify **track / album / playlist** link → **Download**. `spotdl`
   fetches the audio as `.mp3` into `/home/music/Music`.
3. When done, switch **Network → Hotspot** again. The phones reconnect, and the
   downloaded music now plays **fully offline, forever**.

You can also copy your own `.mp3`/`.flac` files into `/home/music/Music` and hit
**Library → Rescan**.

### Live Spotify (only while Online, optional)

In **Online** mode, open Spotify on any device on the same Wi-Fi →
**Devices** → **"Surface RT Music"** (go-librespot). Streams to the AUX jack.

---

## 6. Day-to-day use

- Normal state: **Hotspot mode**. Phones connected, music plays from local
  files out the AUX jack, controlled from either iPhone.
- Want new music or live Spotify: flip **Online**, do your thing, flip back.
- Volume on either phone = the RT's real ALSA master = the actual AUX volume.

---

## 7. Verifying

```sh
curl http://172.16.42.1:8000/healthz       # {"ok":true,...}
curl http://172.16.42.1:8000/api/state     # unified playback state
curl http://172.16.42.1:8000/api/netmode   # {"mode":"hotspot",...}
rc-service mms-server status
rc-service mpd status
```

Logs: `/var/log/mms-server.log`, `/home/music/.mpd/log`,
and (if used) `/var/log/go-librespot.log`.

---

## Troubleshooting

| Symptom | Fix |
|--------|-----|
| No sound on AUX | `aplay -l` → fix `hw:X,Y` in `/etc/asound.conf`; unmute with `amixer`. |
| Volume slider does nothing | Wrong mixer name. Set `MMS_ALSA_MIXER` (e.g. `Headphone`/`PCM`) in `/etc/init.d/mms-server` and restart. |
| Phone can't load the remote | Confirm it joined **ModularMusic**; try `http://172.16.42.1:8000/remote/`; tap ⚙ to set the host. |
| "Go online" does nothing | Check the sudo rule installed (`/etc/sudoers.d/mms-netmode`) and that `iw list` shows AP mode. Check `/var/log/mms-server.log`. |
| Stuck offline after downloading | Flip **Network → Hotspot** in the UI; if needed, `sudo sh deploy/netmode.sh hotspot`. |
| Phones drop when downloading | Expected — single radio. They reconnect when you switch back to Hotspot. |
| Spotify won't appear | Needs Online mode + Premium + the go-librespot binary installed. |
| Two sources can't play at once | `asound.conf` dmix not active — MPD and librespot must both use `default`, not `hw:`. |
