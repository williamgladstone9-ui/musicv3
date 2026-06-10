"""
Global audio output control.

Volume is handled at the ALSA hardware-mixer level rather than per-player. That
way the volume the iPhones control is THE volume of the aux jack, no matter
whether sound is currently coming from Spotify (go-librespot) or a local file
(MPD). One knob, one source of truth.
"""
from __future__ import annotations

import asyncio
import re

from . import config

_VOL_RE = re.compile(r"\[(\d{1,3})%\]")


async def _run(*args: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    return out.decode(errors="replace")


async def get_volume() -> int:
    """Return current master volume as 0-100. Returns -1 if unavailable."""
    try:
        out = await _run("amixer", "-c", config.ALSA_CARD, "get", config.ALSA_MIXER)
    except FileNotFoundError:
        return -1
    matches = _VOL_RE.findall(out)
    if not matches:
        return -1
    # Average channels (handles stereo controls reporting L/R separately).
    vals = [int(m) for m in matches]
    return round(sum(vals) / len(vals))


async def set_volume(percent: int) -> int:
    """Set master volume (0-100). Returns the clamped value applied."""
    percent = max(0, min(100, int(percent)))
    try:
        await _run("amixer", "-c", config.ALSA_CARD, "set",
                   config.ALSA_MIXER, f"{percent}%")
    except FileNotFoundError:
        pass
    return percent


async def change_volume(delta: int) -> int:
    """Nudge volume by delta (e.g. +5 / -5). Returns the new value."""
    current = await get_volume()
    if current < 0:
        current = 50
    return await set_volume(current + delta)


async def is_muted() -> bool:
    try:
        out = await _run("amixer", "-c", config.ALSA_CARD, "get", config.ALSA_MIXER)
    except FileNotFoundError:
        return False
    return "[off]" in out


async def set_mute(muted: bool) -> bool:
    state = "mute" if muted else "unmute"
    try:
        await _run("amixer", "-c", config.ALSA_CARD, "set", config.ALSA_MIXER, state)
    except FileNotFoundError:
        pass
    return muted


async def toggle_mute() -> bool:
    new_state = not await is_muted()
    return await set_mute(new_state)
