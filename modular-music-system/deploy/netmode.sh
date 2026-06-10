#!/bin/sh
# ---------------------------------------------------------------------------
# netmode.sh — flip the RT's SINGLE built-in Wi-Fi between two roles.
#
#   sh netmode.sh hotspot                 -> become the remotes' access point
#   sh netmode.sh online <SSID> <PASS>    -> join a real Wi-Fi to get internet
#
# Called by the server (server/app/netmode.py) via passwordless sudo. Because
# the RT has only one radio, these two modes are mutually exclusive: in hotspot
# mode the iPhones can control playback but there's no internet; flip to online
# only when you need to download new music or stream live Spotify, then flip
# back. Downloaded music plays fine in either mode.
#
# Requires: hostapd, dnsmasq, wpa_supplicant, udhcpc (all in Alpine/pmOS repos).
# ---------------------------------------------------------------------------
set -e

IFACE="${AP_IFACE:-wlan0}"
AP_IP="${AP_IP:-172.16.42.1}"
MODE="$1"

stop_all() {
    rc-service hostapd stop  >/dev/null 2>&1 || true
    rc-service dnsmasq stop   >/dev/null 2>&1 || true
    pkill wpa_supplicant       >/dev/null 2>&1 || true
    pkill udhcpc               >/dev/null 2>&1 || true
    ip addr flush dev "$IFACE" >/dev/null 2>&1 || true
    ip link set "$IFACE" down  >/dev/null 2>&1 || true
    sleep 1
    ip link set "$IFACE" up    >/dev/null 2>&1 || true
}

case "$MODE" in

  hotspot)
    echo "Switching $IFACE to HOTSPOT mode…"
    stop_all
    ip addr add "$AP_IP/24" dev "$IFACE"
    rc-service hostapd start
    rc-service dnsmasq start
    echo "Hotspot up at $AP_IP. iPhones can reconnect now."
    ;;

  online)
    SSID="$2"
    PASS="$3"
    if [ -z "$SSID" ] || [ -z "$PASS" ]; then
        echo "usage: netmode.sh online <SSID> <PASSWORD>" >&2
        exit 2
    fi
    echo "Switching $IFACE to ONLINE (joining '$SSID')…"
    stop_all
    # write a temporary wpa_supplicant config
    WPA_CONF="/tmp/mms_wpa.conf"
    wpa_passphrase "$SSID" "$PASS" > "$WPA_CONF"
    wpa_supplicant -B -i "$IFACE" -c "$WPA_CONF"
    # get an IP via DHCP
    udhcpc -i "$IFACE" -q -n || udhcpc -i "$IFACE" &
    sleep 4
    echo "Online. Internet available for downloads / live Spotify."
    echo "Remotes are offline until you switch back to hotspot."
    ;;

  *)
    echo "usage: netmode.sh {hotspot | online <SSID> <PASS>}" >&2
    exit 1
    ;;
esac
