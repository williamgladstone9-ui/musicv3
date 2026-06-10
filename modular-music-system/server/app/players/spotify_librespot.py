"""
Online backend: go-librespot (real Spotify Connect).

go-librespot (https://github.com/devgianlu/go-librespot) runs the device as a
Spotify Connect target and exposes a small HTTP control API plus a WebSocket
event stream. Requires Spotify Premium and an internet connection -- so this
backend is only "active" when we are online and Spotify has loaded a track.

API endpoints used (go-librespot >= 0.0.x):
  GET  /status
  POST /player/play          {"uri": "..."} (optional)
  POST /player/pause
  POST /player/resume
  POST /player/next
  POST /player/prev
  POST /player/seek          {"position": ms}
  POST /player/repeat_track  {"repeat_track": bool}
  POST /player/shuffle_context {"shuffle_context": bool}
"""
from __future__ import annotations

from typing import Optional

import httpx

from .. import config
from .base import PlayerBackend, PlaybackState, Track


class SpotifyLibrespotBackend(PlayerBackend):
    name = "spotify"

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None

    async def connect(self) -> None:
        self._client = httpx.AsyncClient(base_url=config.LIBRESPOT_BASE, timeout=5.0)

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()

    async def _post(self, path: str, json: dict | None = None) -> bool:
        if not self._client:
            return False
        try:
            r = await self._client.post(path, json=json or {})
            return r.status_code < 400
        except httpx.HTTPError:
            return False

    async def _status(self) -> Optional[dict]:
        if not self._client:
            return None
        try:
            r = await self._client.get("/status")
            if r.status_code >= 400:
                return None
            return r.json()
        except (httpx.HTTPError, ValueError):
            return None

    # --- transport ----------------------------------------------------------
    async def play(self) -> None:
        await self._post("/player/resume")

    async def pause(self) -> None:
        await self._post("/player/pause")

    async def toggle(self) -> None:
        st = await self._status()
        if st and not st.get("paused", True) and not st.get("stopped", True):
            await self.pause()
        else:
            await self.play()

    async def next(self) -> None:
        await self._post("/player/next")

    async def previous(self) -> None:
        await self._post("/player/prev")

    async def seek(self, position: float) -> None:
        await self._post("/player/seek", {"position": int(position * 1000)})

    async def set_repeat(self, on: bool) -> None:
        await self._post("/player/repeat_track", {"repeat_track": on})

    async def set_shuffle(self, on: bool) -> None:
        await self._post("/player/shuffle_context", {"shuffle_context": on})

    async def play_uri(self, uri: str) -> None:
        await self._post("/player/play", {"uri": uri})

    # --- state --------------------------------------------------------------
    async def is_active(self) -> bool:
        st = await self._status()
        if not st:
            return False
        # active if a track is loaded and not stopped
        return bool(st.get("track")) and not st.get("stopped", True)

    async def get_state(self) -> Optional[PlaybackState]:
        st = await self._status()
        if not st:
            return None
        track_info = st.get("track") or {}
        state = PlaybackState()
        state.source = "spotify"
        state.is_playing = not st.get("paused", True) and not st.get("stopped", True)
        state.position = float(st.get("position", 0)) / 1000.0
        state.repeat = bool(st.get("repeat_track", False))
        state.shuffle = bool(st.get("shuffle_context", False))

        artists = track_info.get("artist_names") or track_info.get("artists") or []
        if isinstance(artists, list):
            artist = ", ".join(a if isinstance(a, str) else a.get("name", "") for a in artists)
        else:
            artist = str(artists)

        images = track_info.get("album_cover_url") or track_info.get("image_url")
        state.track = Track(
            title=track_info.get("name", "Spotify"),
            artist=artist or "Spotify",
            album=track_info.get("album_name", ""),
            duration=float(track_info.get("duration", 0)) / 1000.0,
            artwork_url=images,
            uri=track_info.get("uri"),
        )
        return state
