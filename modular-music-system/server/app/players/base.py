"""
Common data shapes shared by every player backend.

Both the MPD (offline) and go-librespot (online) backends normalise their state
into a PlaybackState so the API, the web UI, and the iOS remote never need to
care which source is actually playing.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Track:
    title: str = ""
    artist: str = ""
    album: str = ""
    duration: float = 0.0          # seconds
    artwork_url: Optional[str] = None
    uri: Optional[str] = None      # local file path or spotify uri

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PlaybackState:
    source: str = "none"           # "spotify" | "local" | "none"
    is_playing: bool = False
    position: float = 0.0          # seconds into the track
    volume: int = 0                # 0-100 (global ALSA)
    muted: bool = False
    online: bool = False
    repeat: bool = False
    shuffle: bool = False
    track: Track = field(default_factory=Track)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


class PlayerBackend:
    """Abstract async interface every backend implements."""

    name: str = "base"

    async def connect(self) -> None: ...
    async def close(self) -> None: ...

    async def play(self) -> None: ...
    async def pause(self) -> None: ...
    async def toggle(self) -> None: ...
    async def next(self) -> None: ...
    async def previous(self) -> None: ...
    async def seek(self, position: float) -> None: ...
    async def set_repeat(self, on: bool) -> None: ...
    async def set_shuffle(self, on: bool) -> None: ...

    async def get_state(self) -> PlaybackState:
        return PlaybackState()

    async def is_active(self) -> bool:
        """True if this backend currently has something loaded/playing."""
        return False
