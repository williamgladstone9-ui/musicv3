"""
Offline backend: MPD (Music Player Daemon) playing downloaded local files.

We use python-mpd2 but wrap every call in asyncio.to_thread so the blocking
socket client never stalls the FastAPI event loop. A short-lived connection per
operation keeps things robust against MPD idle timeouts on a low-power device
like the Surface RT.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from mpd import MPDClient, ConnectionError as MPDConnectionError

from .. import config
from .base import PlayerBackend, PlaybackState, Track


class LocalMPDBackend(PlayerBackend):
    name = "local"

    def __init__(self) -> None:
        self._lock = asyncio.Lock()

    # --- low-level helpers --------------------------------------------------
    def _new_client(self) -> MPDClient:
        client = MPDClient()
        client.timeout = 10
        client.connect(config.MPD_HOST, config.MPD_PORT)
        return client

    async def _cmd(self, fn):
        """Run a function that takes an MPDClient, in a worker thread."""
        async with self._lock:
            return await asyncio.to_thread(self._cmd_sync, fn)

    def _cmd_sync(self, fn):
        client = None
        try:
            client = self._new_client()
            return fn(client)
        except (MPDConnectionError, OSError, ConnectionRefusedError):
            return None
        finally:
            if client is not None:
                try:
                    client.close()
                    client.disconnect()
                except Exception:
                    pass

    # --- lifecycle ----------------------------------------------------------
    async def connect(self) -> None:
        # Make sure the library is up to date on startup.
        await self._cmd(lambda c: c.update())

    async def close(self) -> None:
        pass

    # --- transport ----------------------------------------------------------
    async def play(self) -> None:
        await self._cmd(lambda c: c.play())

    async def pause(self) -> None:
        await self._cmd(lambda c: c.pause(1))

    async def toggle(self) -> None:
        def _toggle(c):
            state = c.status().get("state")
            if state == "play":
                c.pause(1)
            else:
                c.play()
        await self._cmd(_toggle)

    async def next(self) -> None:
        await self._cmd(lambda c: c.next())

    async def previous(self) -> None:
        await self._cmd(lambda c: c.previous())

    async def seek(self, position: float) -> None:
        await self._cmd(lambda c: c.seekcur(float(position)))

    async def set_repeat(self, on: bool) -> None:
        await self._cmd(lambda c: c.repeat(1 if on else 0))

    async def set_shuffle(self, on: bool) -> None:
        await self._cmd(lambda c: c.random(1 if on else 0))

    # --- library management -------------------------------------------------
    async def update_library(self) -> None:
        await self._cmd(lambda c: c.update())

    async def list_tracks(self) -> list[dict]:
        def _list(c):
            songs = c.listallinfo()
            out = []
            for s in songs:
                if "file" not in s:
                    continue
                out.append({
                    "uri": s.get("file"),
                    "title": s.get("title") or s.get("file", "").split("/")[-1],
                    "artist": s.get("artist", "Unknown Artist"),
                    "album": s.get("album", ""),
                    "duration": float(s.get("duration", 0) or 0),
                })
            return out
        return await self._cmd(_list) or []

    async def list_playlists(self) -> list[str]:
        def _pl(c):
            return [p.get("playlist") for p in c.listplaylists() if "playlist" in p]
        return await self._cmd(_pl) or []

    async def play_uri(self, uri: str) -> None:
        def _play(c):
            c.clear()
            c.add(uri)
            c.play()
        await self._cmd(_play)

    async def play_all(self) -> None:
        def _all(c):
            c.clear()
            c.add("")  # add entire library root
            c.play()
        await self._cmd(_all)

    async def load_playlist(self, name: str) -> None:
        def _load(c):
            c.clear()
            c.load(name)
            c.play()
        await self._cmd(_load)

    # --- state --------------------------------------------------------------
    async def is_active(self) -> bool:
        status = await self._cmd(lambda c: c.status())
        if not status:
            return False
        return status.get("state") == "play"

    async def get_state(self) -> Optional[PlaybackState]:
        def _state(c):
            return c.status(), c.currentsong()
        res = await self._cmd(_state)
        if not res:
            return None
        status, song = res
        state = PlaybackState()
        state.source = "local"
        state.is_playing = status.get("state") == "play"
        state.position = float(status.get("elapsed", 0) or 0)
        state.repeat = status.get("repeat") == "1"
        state.shuffle = status.get("random") == "1"
        state.track = Track(
            title=song.get("title") or song.get("file", "").split("/")[-1] or "Nothing playing",
            artist=song.get("artist", "Unknown Artist"),
            album=song.get("album", ""),
            duration=float(status.get("duration", song.get("duration", 0)) or 0),
            uri=song.get("file"),
        )
        return state
