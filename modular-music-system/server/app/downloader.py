"""
Download manager: pull Spotify playlists/albums/tracks into local audio files.

Uses spotdl, which reads metadata from the Spotify API and downloads matching
audio so the music plays fully offline later. This is the bridge that makes the
"no internet" requirement possible -- you queue downloads while online, and the
files live on the RT forever.

Downloads run as background subprocesses; progress is parsed from spotdl's
stdout and exposed so the main UI can show a live queue. After each completed
job we trigger an MPD library rescan.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Callable, Optional

from . import config


@dataclass
class DownloadJob:
    id: str
    url: str
    status: str = "queued"      # queued | downloading | done | error
    progress: float = 0.0       # 0-100 (best-effort)
    title: str = ""
    message: str = ""
    log: list[str] = field(default_factory=list)
    created: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["log"] = self.log[-12:]   # keep payload small
        return d


class Downloader:
    def __init__(self, music_dir, on_complete: Optional[Callable] = None) -> None:
        self.music_dir = music_dir
        self.jobs: dict[str, DownloadJob] = {}
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._worker: asyncio.Task | None = None
        self.on_complete = on_complete

    async def start(self) -> None:
        self._worker = asyncio.create_task(self._run_worker())

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()

    def enqueue(self, url: str) -> DownloadJob:
        job = DownloadJob(id=uuid.uuid4().hex[:8], url=url.strip())
        self.jobs[job.id] = job
        self._queue.put_nowait(job.id)
        return job

    def list_jobs(self) -> list[dict]:
        return [j.to_dict() for j in sorted(
            self.jobs.values(), key=lambda j: j.created, reverse=True)]

    def clear_finished(self) -> None:
        self.jobs = {
            jid: j for jid, j in self.jobs.items()
            if j.status in ("queued", "downloading")
        }

    async def _run_worker(self) -> None:
        while True:
            job_id = await self._queue.get()
            job = self.jobs.get(job_id)
            if job:
                await self._download(job)
            self._queue.task_done()

    async def _download(self, job: DownloadJob) -> None:
        job.status = "downloading"
        job.message = "Starting…"
        cmd = [
            "spotdl", "download", job.url,
            "--output", str(self.music_dir / "{artists} - {title}.{output-ext}"),
            "--format", "mp3",
        ]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except FileNotFoundError:
            job.status = "error"
            job.message = "spotdl not installed on the RT"
            return

        downloaded = 0
        assert proc.stdout is not None
        async for raw in proc.stdout:
            line = raw.decode(errors="replace").rstrip()
            if not line:
                continue
            job.log.append(line)
            low = line.lower()
            if "downloaded" in low or "done" in low:
                downloaded += 1
                job.message = line
                # crude but useful progress signal
                job.progress = min(99.0, job.progress + 1)
            elif "error" in low or "skipping" in low:
                job.message = line
            else:
                job.message = line

        rc = await proc.wait()
        if rc == 0:
            job.status = "done"
            job.progress = 100.0
            job.message = "Complete"
            if self.on_complete:
                res = self.on_complete()
                if asyncio.iscoroutine(res):
                    await res
        else:
            job.status = "error"
            job.message = job.message or f"spotdl exited with code {rc}"
