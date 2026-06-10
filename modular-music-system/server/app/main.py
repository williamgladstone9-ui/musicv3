"""
FastAPI application: REST + WebSocket control surface for the whole system.

Serves three things:
  1. JSON API (/api/*)            -> used by both the main UI and the iOS remote
  2. WebSocket (/ws)              -> live state push to every connected client
  3. Static main UI (/)           -> the full controller served to the RT screen

The iOS remotes and the RT screen all speak the same API, so the system is truly
modular: any number of remotes can connect to the RT's hotspot and control it.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from . import netmode
from .manager import PlayerManager
from .downloader import Downloader

app = FastAPI(title=config.APP_TITLE)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # local hotspot only; remotes need free access
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = PlayerManager()
downloader = Downloader(
    config.MUSIC_DIR,
    on_complete=lambda: manager.local.update_library(),
)


# --------------------------------------------------------------------------
# WebSocket hub: broadcast unified state to all clients
# --------------------------------------------------------------------------
class Hub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self._task: asyncio.Task | None = None

    async def register(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def unregister(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: dict) -> None:
        dead = []
        msg = json.dumps(payload)
        for ws in self.clients:
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.unregister(ws)

    async def run(self) -> None:
        while True:
            try:
                state = await manager.get_state()
                await self.broadcast({
                    "type": "state",
                    "state": state.to_dict(),
                    "downloads": downloader.list_jobs(),
                })
            except Exception:
                pass
            await asyncio.sleep(config.STATE_BROADCAST_INTERVAL)


hub = Hub()


# --------------------------------------------------------------------------
# Lifecycle
# --------------------------------------------------------------------------
@app.on_event("startup")
async def _startup() -> None:
    await manager.start()
    await downloader.start()
    hub._task = asyncio.create_task(hub.run())


@app.on_event("shutdown")
async def _shutdown() -> None:
    if hub._task:
        hub._task.cancel()
    await downloader.stop()
    await manager.stop()


# --------------------------------------------------------------------------
# Transport API (used by remotes + main UI)
# --------------------------------------------------------------------------
@app.get("/api/state")
async def api_state():
    state = await manager.get_state()
    return {
        "state": state.to_dict(),
        "downloads": downloader.list_jobs(),
        "preferred_source": manager.preferred_source,
    }


@app.post("/api/playpause")
async def api_playpause():
    await manager.toggle()
    return {"ok": True}


@app.post("/api/play")
async def api_play():
    await manager.play()
    return {"ok": True}


@app.post("/api/pause")
async def api_pause():
    await manager.pause()
    return {"ok": True}


@app.post("/api/next")
async def api_next():
    await manager.next()
    return {"ok": True}


@app.post("/api/previous")
async def api_previous():
    await manager.previous()
    return {"ok": True}


@app.post("/api/seek")
async def api_seek(payload: dict):
    await manager.seek(float(payload.get("position", 0)))
    return {"ok": True}


@app.post("/api/volume")
async def api_volume(payload: dict):
    if "delta" in payload:
        vol = await manager.change_volume(int(payload["delta"]))
    else:
        vol = await manager.set_volume(int(payload.get("value", 50)))
    return {"ok": True, "volume": vol}


@app.post("/api/mute")
async def api_mute():
    muted = await manager.toggle_mute()
    return {"ok": True, "muted": muted}


@app.post("/api/repeat")
async def api_repeat(payload: dict):
    await manager.set_repeat(bool(payload.get("on", False)))
    return {"ok": True}


@app.post("/api/shuffle")
async def api_shuffle(payload: dict):
    await manager.set_shuffle(bool(payload.get("on", False)))
    return {"ok": True}


@app.post("/api/source")
async def api_source(payload: dict):
    manager.set_preferred_source(payload.get("source", "auto"))
    return {"ok": True, "preferred_source": manager.preferred_source}


# --------------------------------------------------------------------------
# Library API (mostly the main UI)
# --------------------------------------------------------------------------
@app.get("/api/library")
async def api_library():
    return {"tracks": await manager.local.list_tracks()}


@app.get("/api/playlists")
async def api_playlists():
    return {"playlists": await manager.local.list_playlists()}


@app.post("/api/library/play")
async def api_library_play(payload: dict):
    uri = payload.get("uri")
    if uri:
        manager.set_preferred_source("local")
        await manager.local.play_uri(uri)
    return {"ok": True}


@app.post("/api/library/playall")
async def api_library_playall():
    manager.set_preferred_source("local")
    await manager.local.play_all()
    return {"ok": True}


@app.post("/api/library/playlist")
async def api_library_playlist(payload: dict):
    name = payload.get("name")
    if name:
        manager.set_preferred_source("local")
        await manager.local.load_playlist(name)
    return {"ok": True}


@app.post("/api/library/rescan")
async def api_library_rescan():
    await manager.local.update_library()
    return {"ok": True}


# --------------------------------------------------------------------------
# Download API (main UI only)
# --------------------------------------------------------------------------
@app.get("/api/downloads")
async def api_downloads():
    return {"downloads": downloader.list_jobs(), "online": manager.connectivity.online}


@app.post("/api/downloads")
async def api_add_download(payload: dict):
    url = payload.get("url", "").strip()
    if not url:
        return JSONResponse({"ok": False, "error": "no url"}, status_code=400)
    if not manager.connectivity.online:
        return JSONResponse(
            {"ok": False, "error": "offline — connect to the internet to download"},
            status_code=409,
        )
    job = downloader.enqueue(url)
    return {"ok": True, "job": job.to_dict()}


@app.post("/api/downloads/clear")
async def api_clear_downloads():
    downloader.clear_finished()
    return {"ok": True}


# --------------------------------------------------------------------------
# WebSocket: receive commands + push state
# --------------------------------------------------------------------------
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await hub.register(ws)
    try:
        # push immediate snapshot
        state = await manager.get_state()
        await ws.send_text(json.dumps({
            "type": "state",
            "state": state.to_dict(),
            "downloads": downloader.list_jobs(),
        }))
        while True:
            raw = await ws.receive_text()
            await _handle_ws_command(json.loads(raw))
    except WebSocketDisconnect:
        hub.unregister(ws)
    except Exception:
        hub.unregister(ws)


async def _handle_ws_command(msg: dict) -> None:
    action = msg.get("action")
    if action == "playpause":
        await manager.toggle()
    elif action == "next":
        await manager.next()
    elif action == "previous":
        await manager.previous()
    elif action == "volume":
        if "delta" in msg:
            await manager.change_volume(int(msg["delta"]))
        else:
            await manager.set_volume(int(msg.get("value", 50)))
    elif action == "mute":
        await manager.toggle_mute()
    elif action == "seek":
        await manager.seek(float(msg.get("position", 0)))


@app.get("/healthz")
async def healthz():
    return {"ok": True, "version": "1.0.0"}


# --------------------------------------------------------------------------
# Network mode (single built-in radio): hotspot <-> online
# The RT has only its built-in Wi-Fi, so it can either BE the remotes' hotspot
# OR be a client on a real network to download -- not both at once. The main UI
# flips this; remotes briefly drop while online, then reconnect after.
# --------------------------------------------------------------------------
@app.get("/api/netmode")
async def api_netmode_get():
    return {
        "mode": await netmode.current(),
        "online": manager.connectivity.online,
        "known_networks": netmode.list_known(),
    }


@app.post("/api/netmode")
async def api_netmode_set(payload: dict):
    mode = payload.get("mode", "hotspot")
    ssid = payload.get("ssid")
    password = payload.get("password")
    result = await netmode.switch(mode, ssid=ssid, password=password)
    return {"ok": result.get("ok", False), **result}


# --------------------------------------------------------------------------
# Static UIs (mounted LAST so every /api/* and /healthz route wins first).
#   /remote/  -> the phone remote web app (Add to Home Screen on the iPhones)
#   /         -> the full main control UI (RT touchscreen)
# --------------------------------------------------------------------------
_remote_dir = Path(__file__).resolve().parent.parent.parent / "remote-ui"
if _remote_dir.exists():
    app.mount("/remote", StaticFiles(directory=str(_remote_dir), html=True), name="remote")

_ui_dir = Path(__file__).resolve().parent.parent.parent / "main-ui"
if _ui_dir.exists():
    app.mount("/", StaticFiles(directory=str(_ui_dir), html=True), name="ui")
