"""
Single-radio network mode switching.

The Surface RT has ONE built-in Wi-Fi. So it can't simultaneously be the
remotes' hotspot AND a client on your home Wi-Fi to download music. This module
flips the single radio between two modes:

    "hotspot"  -> RT is the access point; the iPhones connect here (no internet).
                  This is the normal, everyday playback mode.

    "online"   -> RT joins a real Wi-Fi network as a client to fetch downloads /
                  stream live Spotify. The hotspot is down during this, so the
                  remotes drop until you switch back.

Implementation calls the helper script deploy/netmode.sh, which does the actual
hostapd/wpa_supplicant juggling. We keep all privileged work in that one script
so it can be granted passwordless sudo cleanly. If the script isn't present
(e.g. running on a dev laptop) the calls degrade gracefully.

Saved known networks live in a small JSON so you only enter a Wi-Fi password
once; afterwards "go online" reuses it.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from . import config

_SCRIPT = Path(__file__).resolve().parent.parent.parent / "deploy" / "netmode.sh"
_STATE_FILE = config.MUSIC_DIR.parent / ".mms_netmode.json"
_KNOWN_FILE = config.MUSIC_DIR.parent / ".mms_networks.json"


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def _write_json(path: Path, data) -> None:
    try:
        path.write_text(json.dumps(data))
    except Exception:
        pass


async def _run(*args: str) -> tuple[int, str]:
    if not _SCRIPT.exists():
        # Dev/no-hardware fallback: pretend success so the UI still works.
        return 0, "netmode.sh not present (dev mode)"
    try:
        proc = await asyncio.create_subprocess_exec(
            "sudo", "-n", "sh", str(_SCRIPT), *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate()
        return proc.returncode, out.decode(errors="replace")
    except FileNotFoundError:
        return 1, "sudo/sh not available"


async def current() -> str:
    state = _read_json(_STATE_FILE, {"mode": "hotspot"})
    return state.get("mode", "hotspot")


def list_known() -> list[str]:
    nets = _read_json(_KNOWN_FILE, {})
    return sorted(nets.keys())


async def switch(mode: str, ssid: str | None = None, password: str | None = None) -> dict:
    if mode not in ("hotspot", "online"):
        return {"ok": False, "error": "mode must be 'hotspot' or 'online'"}

    if mode == "hotspot":
        rc, out = await _run("hotspot")
        if rc == 0:
            _write_json(_STATE_FILE, {"mode": "hotspot"})
        return {"ok": rc == 0, "log": out, "mode": "hotspot"}

    # mode == "online"
    known = _read_json(_KNOWN_FILE, {})
    if ssid and password:
        known[ssid] = password
        _write_json(_KNOWN_FILE, known)
    elif ssid and ssid in known:
        password = known[ssid]
    elif not ssid and known:
        # use the most recently saved network
        ssid = list(known.keys())[-1]
        password = known[ssid]

    if not ssid or not password:
        return {"ok": False, "error": "need ssid + password the first time"}

    rc, out = await _run("online", ssid, password)
    if rc == 0:
        _write_json(_STATE_FILE, {"mode": "online", "ssid": ssid})
    return {"ok": rc == 0, "log": out, "mode": "online", "ssid": ssid}
