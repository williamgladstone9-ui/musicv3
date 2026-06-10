"""
PlayerManager: the brain that unifies both backends into one player.

Source-selection rules:
  * If Spotify (go-librespot) is actively playing AND we're online -> Spotify is
    the active source.
  * Otherwise -> local MPD files.
  * Transport commands (play/pause/next/...) are routed to whichever source is
    currently active. The user can also force a source from the main UI.

Volume is always global (ALSA), independent of source -- see audio.py.
"""
from __future__ import annotations

from typing import Optional

from . import audio
from .connectivity import Connectivity
from .players.base import PlaybackState
from .players.local_mpd import LocalMPDBackend
from .players.spotify_librespot import SpotifyLibrespotBackend


class PlayerManager:
    def __init__(self) -> None:
        self.local = LocalMPDBackend()
        self.spotify = SpotifyLibrespotBackend()
        self.connectivity = Connectivity()
        # "auto" | "spotify" | "local"
        self.preferred_source = "auto"

    async def start(self) -> None:
        await self.connectivity.start()
        await self.local.connect()
        await self.spotify.connect()

    async def stop(self) -> None:
        await self.connectivity.stop()
        await self.local.close()
        await self.spotify.close()

    # --- source resolution --------------------------------------------------
    async def active_backend(self):
        """Decide which backend owns the current transport controls."""
        online = self.connectivity.online

        if self.preferred_source == "local":
            return self.local
        if self.preferred_source == "spotify":
            return self.spotify if online else self.local

        # auto: prefer spotify only if online AND it is actually playing/loaded
        if online and await self.spotify.is_active():
            return self.spotify
        return self.local

    def set_preferred_source(self, source: str) -> None:
        if source in ("auto", "spotify", "local"):
            self.preferred_source = source

    # --- transport (routed) -------------------------------------------------
    async def toggle(self):
        await (await self.active_backend()).toggle()

    async def play(self):
        await (await self.active_backend()).play()

    async def pause(self):
        await (await self.active_backend()).pause()

    async def next(self):
        await (await self.active_backend()).next()

    async def previous(self):
        await (await self.active_backend()).previous()

    async def seek(self, position: float):
        await (await self.active_backend()).seek(position)

    async def set_repeat(self, on: bool):
        await (await self.active_backend()).set_repeat(on)

    async def set_shuffle(self, on: bool):
        await (await self.active_backend()).set_shuffle(on)

    # --- volume (global) ----------------------------------------------------
    async def set_volume(self, percent: int) -> int:
        return await audio.set_volume(percent)

    async def change_volume(self, delta: int) -> int:
        return await audio.change_volume(delta)

    async def toggle_mute(self) -> bool:
        return await audio.toggle_mute()

    # --- unified state ------------------------------------------------------
    async def get_state(self) -> PlaybackState:
        backend = await self.active_backend()
        state: Optional[PlaybackState] = await backend.get_state()
        if state is None:
            state = PlaybackState()
        state.online = self.connectivity.online
        state.volume = await audio.get_volume()
        state.muted = await audio.is_muted()
        return state
