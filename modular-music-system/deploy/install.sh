#!/bin/sh
# ---------------------------------------------------------------------------
# install.sh — one-shot installer for the Modular Music System on the Surface RT
# (postmarketOS / Alpine / OpenRC). Run as root from the repo root:
#
#     sh deploy/install.sh
#
# It will:
#   1. install system packages (mpd, alsa, python, build deps, ffmpeg)
#   2. create the `music` user + library folder
#   3. set up the shared ALSA dmix output (-> AUX jack)
#   4. install the Python server into a venv (FastAPI + spotdl)
#   5. install go-librespot (Spotify Connect)
#   6. install + enable the OpenRC services
#   7. install the single-radio network switcher (hotspot <-> online)
#
# Hotspot is handled separately by deploy/setup-hotspot.sh
#
# After this you only ever touch three devices: the RT + two iPhones. The
# iPhones use the remote *web app* (Safari -> Add to Home Screen) -- no Mac,
# no Xcode, no App Store.
# ---------------------------------------------------------------------------
set -e
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
MUSIC_USER="music"
MUSIC_HOME="/home/$MUSIC_USER"

echo "==> [1/6] Installing system packages"
apk update
apk add --no-cache \
    python3 py3-pip py3-virtualenv \
    mpd mpc alsa-utils alsa-lib \
    ffmpeg git curl \
    build-base python3-dev \
    hostapd dnsmasq wpa_supplicant sudo iw

echo "==> [2/6] Creating '$MUSIC_USER' user and library"
id "$MUSIC_USER" >/dev/null 2>&1 || adduser -D "$MUSIC_USER"
addgroup "$MUSIC_USER" audio || true
mkdir -p "$MUSIC_HOME/Music" "$MUSIC_HOME/.mpd/playlists" "$MUSIC_HOME/.config/go-librespot"
# copy the project into the music user's home
cp -r "$REPO_DIR" "$MUSIC_HOME/modular-music-system" 2>/dev/null || true
chown -R "$MUSIC_USER:$MUSIC_USER" "$MUSIC_HOME"

echo "==> [3/6] Configuring ALSA shared output (AUX jack)"
cp "$REPO_DIR/deploy/configs/asound.conf" /etc/asound.conf
cp "$REPO_DIR/deploy/configs/mpd.conf" /etc/mpd.conf
# unmute + set a sane starting volume on the headphone/master control
amixer -c 0 set Master unmute 60% || true
amixer -c 0 set Headphone unmute 60% || true
alsactl store || true

echo "==> [4/6] Installing Python server (venv + spotdl)"
SERVER_DIR="$MUSIC_HOME/modular-music-system/server"
python3 -m venv "$SERVER_DIR/.venv"
"$SERVER_DIR/.venv/bin/pip" install --upgrade pip
"$SERVER_DIR/.venv/bin/pip" install -r "$SERVER_DIR/requirements.txt"
chown -R "$MUSIC_USER:$MUSIC_USER" "$SERVER_DIR/.venv"

echo "==> [5/6] Installing go-librespot"
ARCH="$(uname -m)"
case "$ARCH" in
    armv7l|armv7) GLR_ARCH="armv6" ;;     # Surface RT = 32-bit ARM (Tegra)
    aarch64)      GLR_ARCH="arm64" ;;
    x86_64)       GLR_ARCH="amd64" ;;
    *)            GLR_ARCH="armv6" ;;
esac
echo "    detected arch $ARCH -> go-librespot $GLR_ARCH"
echo "    NOTE: download the matching release binary from"
echo "      https://github.com/devgianlu/go-librespot/releases"
echo "    and place it at /usr/local/bin/go-librespot (chmod +x)."
cp "$REPO_DIR/deploy/configs/go-librespot.yml" "$MUSIC_HOME/.config/go-librespot/config.yml"
chown -R "$MUSIC_USER:$MUSIC_USER" "$MUSIC_HOME/.config"

echo "==> [6/7] Installing OpenRC services"
cp "$REPO_DIR/deploy/openrc/mms-server"   /etc/init.d/mms-server
cp "$REPO_DIR/deploy/openrc/go-librespot" /etc/init.d/go-librespot
chmod +x /etc/init.d/mms-server /etc/init.d/go-librespot

rc-update add mpd default || true
rc-update add go-librespot default || true
rc-update add mms-server default || true

rc-service mpd restart || rc-service mpd start || true
rc-service go-librespot start || true
rc-service mms-server start || true

echo "==> [7/7] Installing single-radio network switcher + sudo rule"
# The server flips the one Wi-Fi between hotspot and online via netmode.sh.
# Allow the 'music' user to run JUST that script as root, passwordless.
chmod +x "$MUSIC_HOME/modular-music-system/deploy/netmode.sh"
echo "$MUSIC_USER ALL=(root) NOPASSWD: /bin/sh $MUSIC_HOME/modular-music-system/deploy/netmode.sh *" \
    > /etc/sudoers.d/mms-netmode
chmod 0440 /etc/sudoers.d/mms-netmode

cat <<EOF

============================================================
 Modular Music System installed.  Just 3 devices needed:
 the Surface RT + your two iPhone 5s. No Mac, no Wi-Fi dongle.

   Main control UI (RT screen):  http://localhost:8000
   Phone remote web app:         http://music.local:8000/remote/

 Next steps:
   1. sh deploy/setup-hotspot.sh     # turn the RT into the Wi-Fi AP
   2. (optional Spotify streaming) drop the go-librespot binary at
      /usr/local/bin/go-librespot  and pair it once while online.
   3. On each iPhone 5s:
        a. join the "ModularMusic" Wi-Fi
        b. open Safari -> http://music.local:8000/remote/
        c. Share -> "Add to Home Screen"  (now it's an app icon)
   4. To add music: in the main UI go to Downloads -> "Go online",
      paste Spotify links, download, then switch back to Hotspot.

 Volume from the iPhones controls the ALSA master = the real AUX volume.
============================================================
EOF
