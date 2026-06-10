#!/bin/sh
# ===========================================================================
#  Modular Music System  —  ONE COMMAND SETS UP EVERYTHING
# ===========================================================================
#  Run this single command on the Surface RT (postmarketOS) as root:
#
#      sudo sh setup.sh
#
#  That's it. It does the whole thing end to end:
#     1. installs every package          (mpd, alsa, python, hostapd, …)
#     2. creates the music user + library
#     3. configures audio -> the AUX / headphone jack
#     4. installs the Python server (FastAPI + spotdl) in a venv
#     5. installs all OpenRC services and the single-radio network switcher
#     6. turns the RT's built-in Wi-Fi into the "ModularMusic" hotspot
#     7. (optional) wires up go-librespot for live Spotify
#     8. starts everything and verifies it's actually running
#
#  Customise without editing the file, e.g.:
#      sudo AP_SSID="MyMusic" AP_PASS="supersecret" sh setup.sh
#
#  Optional environment variables:
#      AP_SSID      hotspot name           (default: ModularMusic)
#      AP_PASS      hotspot password       (default: musicbox123  — CHANGE IT)
#      AP_IFACE     wifi interface         (default: wlan0)
#      ALSA_MIXER   volume control name    (default: auto-detect)
#      WITH_SPOTIFY yes|no live streaming  (default: ask)
# ===========================================================================
set -e

# ---- pretty output --------------------------------------------------------
GREEN="$(printf '\033[1;32m')"; BLUE="$(printf '\033[1;34m')"
YELLOW="$(printf '\033[1;33m')"; RED="$(printf '\033[1;31m')"
BOLD="$(printf '\033[1m')"; RESET="$(printf '\033[0m')"
say()  { printf "%s\n" "${BLUE}${BOLD}==>${RESET} ${BOLD}$*${RESET}"; }
ok()   { printf "%s\n" "   ${GREEN}✓${RESET} $*"; }
warn() { printf "%s\n" "   ${YELLOW}!${RESET} $*"; }
err()  { printf "%s\n" "   ${RED}✗${RESET} $*"; }
step() { printf "\n%s\n" "${BOLD}── $* ──${RESET}"; }

# ---- preflight ------------------------------------------------------------
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
MUSIC_USER="music"
MUSIC_HOME="/home/$MUSIC_USER"
AP_SSID="${AP_SSID:-ModularMusic}"
AP_PASS="${AP_PASS:-musicbox123}"
AP_IFACE="${AP_IFACE:-wlan0}"
AP_IP="${AP_IP:-172.16.42.1}"

printf "\n%s\n" "${GREEN}${BOLD}🎵  Modular Music System — one-shot setup${RESET}"
printf "%s\n\n" "    RT brain + 2 iPhone remotes, audio out the AUX jack."

if [ "$(id -u)" != "0" ]; then
    err "Please run as root:  sudo sh setup.sh"
    exit 1
fi

if ! command -v apk >/dev/null 2>&1; then
    err "This expects Alpine/postmarketOS (the 'apk' package manager wasn't found)."
    err "Run it on the Surface RT, not on this PC."
    exit 1
fi

if [ "$AP_PASS" = "musicbox123" ]; then
    warn "Using the DEFAULT hotspot password 'musicbox123'."
    warn "Re-run with  sudo AP_PASS=\"yourpassword\" sh setup.sh  to change it."
fi

# Decide on Spotify streaming
WITH_SPOTIFY="${WITH_SPOTIFY:-}"
if [ -z "$WITH_SPOTIFY" ]; then
    printf "\n%s" "${BOLD}Enable live Spotify streaming when online? (needs Premium) [y/N]: ${RESET}"
    read ans 2>/dev/null || ans="n"
    case "$ans" in y|Y|yes|YES) WITH_SPOTIFY="yes" ;; *) WITH_SPOTIFY="no" ;; esac
fi

# ===========================================================================
step "STEP 1/8 — System packages"
# ===========================================================================
say "Updating package index"
apk update >/dev/null
say "Installing packages (this is the long part)…"
apk add --no-cache \
    python3 py3-pip py3-virtualenv \
    mpd mpc alsa-utils alsa-lib \
    ffmpeg git curl \
    build-base python3-dev \
    hostapd dnsmasq wpa_supplicant sudo iw >/dev/null
ok "All packages installed"

# ===========================================================================
step "STEP 2/8 — Music user & library"
# ===========================================================================
id "$MUSIC_USER" >/dev/null 2>&1 || adduser -D "$MUSIC_USER"
addgroup "$MUSIC_USER" audio 2>/dev/null || true
mkdir -p "$MUSIC_HOME/Music" "$MUSIC_HOME/.mpd/playlists" "$MUSIC_HOME/.config/go-librespot"

# Copy the project into the music user's home (idempotent)
if [ "$REPO_DIR" != "$MUSIC_HOME/modular-music-system" ]; then
    rm -rf "$MUSIC_HOME/modular-music-system"
    cp -r "$REPO_DIR" "$MUSIC_HOME/modular-music-system"
fi
PROJECT="$MUSIC_HOME/modular-music-system"
chown -R "$MUSIC_USER:$MUSIC_USER" "$MUSIC_HOME"
ok "User '$MUSIC_USER' ready; library at $MUSIC_HOME/Music"

# ===========================================================================
step "STEP 3/8 — Audio output (AUX / headphone jack)"
# ===========================================================================
cp "$PROJECT/deploy/configs/asound.conf" /etc/asound.conf
cp "$PROJECT/deploy/configs/mpd.conf" /etc/mpd.conf

# Auto-detect the headphone card if it isn't card 0.
CARD="$(aplay -l 2>/dev/null | grep -iE 'headphone|headset|analog' | head -n1 | sed -n 's/^card \([0-9]\).*/\1/p')"
CARD="${CARD:-0}"
if [ "$CARD" != "0" ]; then
    warn "Headphone output looks like card $CARD; updating /etc/asound.conf"
    sed -i "s/hw:0,0/hw:$CARD,0/; s/card 0/card $CARD/" /etc/asound.conf
fi

# Unmute & set a sane starting level on whatever the master control is called.
MIXER="${ALSA_MIXER:-}"
if [ -z "$MIXER" ]; then
    for m in Master Headphone PCM Speaker; do
        if amixer -c "$CARD" sget "$m" >/dev/null 2>&1; then MIXER="$m"; break; fi
    done
fi
MIXER="${MIXER:-Master}"
amixer -c "$CARD" set "$MIXER" unmute 60% >/dev/null 2>&1 || true
alsactl store >/dev/null 2>&1 || true
ok "Audio routed to card $CARD via ALSA dmix; volume mixer = '$MIXER'"

# ===========================================================================
step "STEP 4/8 — Python server (FastAPI + spotdl)"
# ===========================================================================
SERVER_DIR="$PROJECT/server"
say "Creating virtualenv"
python3 -m venv "$SERVER_DIR/.venv"
say "Installing Python dependencies"
"$SERVER_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$SERVER_DIR/.venv/bin/pip" install -r "$SERVER_DIR/requirements.txt" >/dev/null
chown -R "$MUSIC_USER:$MUSIC_USER" "$SERVER_DIR/.venv"
ok "Server installed"

# ===========================================================================
step "STEP 5/8 — Services & network switcher"
# ===========================================================================
# OpenRC service for the server
cp "$PROJECT/deploy/openrc/mms-server" /etc/init.d/mms-server
chmod +x /etc/init.d/mms-server
# Pass the detected mixer to the service so volume works.
if ! grep -q "MMS_ALSA_MIXER" /etc/init.d/mms-server; then
    sed -i "/^name=/i export MMS_ALSA_MIXER=\"$MIXER\"\nexport MMS_ALSA_CARD=\"$CARD\"" /etc/init.d/mms-server
fi

# Single-radio switcher + locked-down sudo rule
chmod +x "$PROJECT/deploy/netmode.sh"
echo "$MUSIC_USER ALL=(root) NOPASSWD: /bin/sh $PROJECT/deploy/netmode.sh *" \
    > /etc/sudoers.d/mms-netmode
chmod 0440 /etc/sudoers.d/mms-netmode

rc-update add mpd default >/dev/null 2>&1 || true
rc-update add mms-server default >/dev/null 2>&1 || true
ok "OpenRC services registered; network switcher armed"

# ===========================================================================
step "STEP 6/8 — Wi-Fi hotspot (built-in radio)"
# ===========================================================================
mkdir -p /etc/hostapd /etc/dnsmasq.d /etc/network/interfaces.d

cat > /etc/hostapd/hostapd.conf <<EOF
interface=$AP_IFACE
driver=nl80211
ssid=$AP_SSID
hw_mode=g
channel=6
auth_algs=1
wpa=2
wpa_passphrase=$AP_PASS
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
EOF

cat > /etc/dnsmasq.d/hotspot.conf <<EOF
interface=$AP_IFACE
bind-interfaces
dhcp-range=172.16.42.10,172.16.42.50,255.255.255.0,12h
address=/music.local/$AP_IP
EOF

rc-update add hostapd default >/dev/null 2>&1 || true
rc-update add dnsmasq default >/dev/null 2>&1 || true

# Bring the AP up now via the netmode switcher (handles IP + services).
sh "$PROJECT/deploy/netmode.sh" hotspot >/dev/null 2>&1 || \
    warn "Could not start the hotspot now (will start on next boot)"
# Record current mode for the UI.
echo '{"mode":"hotspot"}' > "$MUSIC_HOME/.mms_netmode.json"
chown "$MUSIC_USER:$MUSIC_USER" "$MUSIC_HOME/.mms_netmode.json" 2>/dev/null || true
ok "Hotspot '$AP_SSID' configured on $AP_IFACE ($AP_IP / music.local)"

# ===========================================================================
step "STEP 7/8 — Spotify streaming (optional)"
# ===========================================================================
cp "$PROJECT/deploy/configs/go-librespot.yml" "$MUSIC_HOME/.config/go-librespot/config.yml"
chown -R "$MUSIC_USER:$MUSIC_USER" "$MUSIC_HOME/.config"
cp "$PROJECT/deploy/openrc/go-librespot" /etc/init.d/go-librespot
chmod +x /etc/init.d/go-librespot

if [ "$WITH_SPOTIFY" = "yes" ]; then
    ARCH="$(uname -m)"
    case "$ARCH" in
        armv7l|armv7) GLR="armv6" ;;
        aarch64)      GLR="arm64" ;;
        x86_64)       GLR="amd64" ;;
        *)            GLR="armv6" ;;
    esac
    if [ -x /usr/local/bin/go-librespot ]; then
        ok "go-librespot already installed"
    else
        say "Fetching go-librespot ($GLR) latest release"
        URL="$(curl -fsSL https://api.github.com/repos/devgianlu/go-librespot/releases/latest \
            2>/dev/null | grep -o "https://[^\" ]*linux_${GLR}[^\" ]*\.tar\.gz" | head -n1)"
        if [ -n "$URL" ] && curl -fsSL "$URL" -o /tmp/glr.tgz 2>/dev/null; then
            tar -xzf /tmp/glr.tgz -C /tmp go-librespot 2>/dev/null || tar -xzf /tmp/glr.tgz -C /tmp 2>/dev/null
            install -m755 "$(find /tmp -maxdepth 2 -name go-librespot -type f | head -n1)" /usr/local/bin/go-librespot 2>/dev/null \
                && ok "go-librespot installed" \
                || warn "Auto-install failed — drop the binary at /usr/local/bin/go-librespot later."
        else
            warn "Couldn't auto-download (no internet?). Place the binary at"
            warn "/usr/local/bin/go-librespot manually; the rest works without it."
        fi
    fi
    [ -x /usr/local/bin/go-librespot ] && rc-update add go-librespot default >/dev/null 2>&1 || true
else
    ok "Skipping live Spotify (downloaded music still works fully)"
fi

# ===========================================================================
step "STEP 8/8 — Start & verify"
# ===========================================================================
rc-service mpd restart >/dev/null 2>&1 || rc-service mpd start >/dev/null 2>&1 || true
[ -x /usr/local/bin/go-librespot ] && rc-service go-librespot restart >/dev/null 2>&1 || true
rc-service mms-server restart >/dev/null 2>&1 || rc-service mms-server start >/dev/null 2>&1 || true

# Give the server a moment, then health-check it.
say "Waiting for the server to come up…"
HEALTHY="no"
i=0
while [ "$i" -lt 15 ]; do
    if curl -fsS "http://127.0.0.1:8000/healthz" >/dev/null 2>&1; then HEALTHY="yes"; break; fi
    i=$((i + 1)); sleep 1
done

check() { # name  command
    if eval "$2" >/dev/null 2>&1; then ok "$1"; else err "$1"; fi
}
echo
check "Server responding on :8000"        "curl -fsS http://127.0.0.1:8000/healthz"
check "Main control UI served"            "curl -fsS http://127.0.0.1:8000/ | grep -qi 'Modular Music'"
check "Phone remote app served"           "curl -fsS http://127.0.0.1:8000/remote/ | grep -qi 'Music Remote'"
check "MPD running"                        "rc-service mpd status"
check "Hotspot service running"            "rc-service hostapd status"

# ===========================================================================
# Done
# ===========================================================================
RTIP="$(ip -4 addr show "$AP_IFACE" 2>/dev/null | sed -n 's/.*inet \([0-9.]*\).*/\1/p' | head -n1)"
RTIP="${RTIP:-$AP_IP}"

printf "\n%s\n" "${GREEN}${BOLD}============================================================${RESET}"
if [ "$HEALTHY" = "yes" ]; then
    printf "%s\n" "${GREEN}${BOLD}  ✅  ALL SET — everything is installed and running.${RESET}"
else
    printf "%s\n" "${YELLOW}${BOLD}  ⚠  Installed, but the server didn't answer yet.${RESET}"
    printf "%s\n" "      Check:  rc-service mms-server status ; tail /var/log/mms-server.log"
fi
printf "%s\n" "${GREEN}${BOLD}============================================================${RESET}"
cat <<EOF

  ${BOLD}On the RT screen:${RESET}   http://localhost:8000

  ${BOLD}On each iPhone 5s:${RESET}
    1) Wi-Fi  →  join  "${BOLD}$AP_SSID${RESET}"   (password: $AP_PASS)
    2) Safari →  ${BOLD}http://music.local:8000/remote/${RESET}
                 (or http://$RTIP:8000/remote/)
    3) Share  →  ${BOLD}Add to Home Screen${RESET}   (now it's an app icon)

  ${BOLD}To add music:${RESET}  open the main UI → Downloads → "Go online",
  paste Spotify links, download, then switch back to Hotspot.
  Downloaded music plays with no internet, out the AUX jack.

  Just three devices. You're done. 🎶
EOF
