"""
Online/offline detection.

We don't trust "WiFi is up" -- the RT's own hotspot interface is always up. We
actually test whether we can reach the internet (Spotify) so we know if the
streaming backend is usable. Runs as a lightweight background poll.
"""
from __future__ import annotations

import asyncio
import socket

from . import config


class Connectivity:
    def __init__(self) -> None:
        self.online: bool = False
        self._task: asyncio.Task | None = None

    async def _check_once(self) -> bool:
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, self._tcp_probe)
            return True
        except OSError:
            return False

    def _tcp_probe(self) -> None:
        # TCP connect to Spotify API on 443 -> proves real internet + DNS.
        with socket.create_connection((config.ONLINE_CHECK_HOST, 443), timeout=3):
            pass

    async def _loop(self) -> None:
        while True:
            self.online = await self._check_once()
            await asyncio.sleep(config.ONLINE_CHECK_INTERVAL)

    async def start(self) -> None:
        self.online = await self._check_once()
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
