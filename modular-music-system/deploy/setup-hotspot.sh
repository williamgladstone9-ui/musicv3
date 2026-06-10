#!/bin/sh
# ---------------------------------------------------------------------------
# setup-hotspot.sh
# Turn the Surface RT (postmarketOS) into a self-contained Wi-Fi access point so
# the two iPhone 5s remotes can connect with NO internet involved.
#
# The RT becomes the gateway at 172.16.42.1. The Music Remote app defaults to
# that address. Everything (UI, API, WebSocket, audio control) lives on the RT.
#
# Uses hostapd + dnsmasq. Run as root.  sh setup-hotspot.sh
# ---------------------------------------------------------------------------
set -e

AP_IFACE="${AP_IFACE:-wlan0}"
AP_SSID="${AP_SSID:-ModularMusic}"
AP_PASS="${AP_PASS:-musicbox123}"     # CHANGE THIS (min 8 chars)
AP_IP="${AP_IP:-172.16.42.1}"
AP_RANGE_START="172.16.42.10"
AP_RANGE_END="172.16.42.50"

echo "==> Installing hostapd + dnsmasq"
apk add --no-cache hostapd dnsmasq

echo "==> Configuring hostapd ($AP_SSID on $AP_IFACE)"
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

echo "==> Giving $AP_IFACE a static IP ($AP_IP)"
cat > /etc/network/interfaces.d/$AP_IFACE <<EOF
auto $AP_IFACE
iface $AP_IFACE inet static
    address $AP_IP
    netmask 255.255.255.0
EOF

echo "==> Configuring dnsmasq (DHCP for the iPhones)"
cat > /etc/dnsmasq.d/hotspot.conf <<EOF
interface=$AP_IFACE
bind-interfaces
dhcp-range=$AP_RANGE_START,$AP_RANGE_END,255.255.255.0,12h
# Resolve a friendly name -> the RT, so the remotes can use http://music.local
address=/music.local/$AP_IP
EOF

echo "==> Enabling services at boot (OpenRC)"
rc-update add hostapd default || true
rc-update add dnsmasq default || true

echo "==> Bringing the AP up now"
ifup $AP_IFACE || ip addr add $AP_IP/24 dev $AP_IFACE
rc-service hostapd restart || rc-service hostapd start
rc-service dnsmasq restart || rc-service dnsmasq start

cat <<EOF

------------------------------------------------------------
 Hotspot ready.
   SSID:     $AP_SSID
   Password: $AP_PASS
   RT IP:    $AP_IP   (also http://music.local:8000)
 On each iPhone 5s:
   1. Settings -> Wi-Fi -> join "$AP_SSID"
   2. Open the Music Remote app (host is preset to $AP_IP)
------------------------------------------------------------
EOF
