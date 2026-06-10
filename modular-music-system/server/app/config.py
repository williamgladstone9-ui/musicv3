"""
Central configuration for the Modular Music System server.

Everything that depends on the host (paths, ports, device names) lives here so the
rest of the code stays portable. Values can be overridden with environment
variables, which is handy on the Surface RT vs. a dev laptop.
"""
from __future__ import annotations

import os
from pathlib import Path


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default)


# --- Networking ------------------------------------------------------------
HOST = _env("MMS_HOST", "0.0.0.0")          # listen on all interfaces (hotspot)
PORT = int(_env("MMS_PORT", "8000"))

# --- Music library ---------------------------------------------------------
# Where downloaded / local audio lives. This is also MPD's music_directory.
MUSIC_DIR = Path(_env("MMS_MUSIC_DIR", str(Path.home() / "Music")))

# --- MPD (offline local-file backend) -------------------------------------
MPD_HOST = _env("MMS_MPD_HOST", "127.0.0.1")
MPD_PORT = int(_env("MMS_MPD_PORT", "6600"))

# --- go-librespot (online real-Spotify backend) ---------------------------
# go-librespot exposes an HTTP + WebSocket control API.
LIBRESPOT_HOST = _env("MMS_LIBRESPOT_HOST", "127.0.0.1")
LIBRESPOT_PORT = int(_env("MMS_LIBRESPOT_PORT", "3678"))
LIBRESPOT_BASE = f"http://{LIBRESPOT_HOST}:{LIBRESPOT_PORT}"
LIBRESPOT_WS = f"ws://{LIBRESPOT_HOST}:{LIBRESPOT_PORT}/events"

# --- Audio / volume --------------------------------------------------------
# ALSA hardware mixer control used for the global aux-out volume.
# On the Surface RT the headphone jack is usually "Master" or "PCM".
ALSA_CARD = _env("MMS_ALSA_CARD", "0")
ALSA_MIXER = _env("MMS_ALSA_MIXER", "Master")

# --- Connectivity ----------------------------------------------------------
# Host we ping to decide "are we online?" (controls Spotify-stream availability).
ONLINE_CHECK_HOST = _env("MMS_ONLINE_CHECK_HOST", "api.spotify.com")
ONLINE_CHECK_INTERVAL = float(_env("MMS_ONLINE_CHECK_INTERVAL", "10"))

# --- Misc ------------------------------------------------------------------
STATE_BROADCAST_INTERVAL = float(_env("MMS_BROADCAST_INTERVAL", "1.0"))
APP_TITLE = "Modular Music System"

MUSIC_DIR.mkdir(parents=True, exist_ok=True)
