"""Job persistence. SQLite, because a queue that forgets is worse than none."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .models import Job, JobState, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    state       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    payload     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_created_at ON jobs (created_at DESC);
CREATE TABLE IF NOT EXISTS flags (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      TEXT NOT NULL,
    owner       TEXT NOT NULL,
    fact        TEXT NOT NULL,
    note        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL
);
"""


class JobStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        return conn

    # --- sync core, so tests can drive it without an event loop ---------- #

    def save_sync(self, job: Job) -> Job:
        job.updated_at = utcnow()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO jobs (id, url, state, created_at, updated_at, payload)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       state=excluded.state,
                       updated_at=excluded.updated_at,
                       payload=excluded.payload""",
                (
                    job.id,
                    job.url,
                    job.state.value,
                    job.created_at.isoformat(),
                    job.updated_at.isoformat(),
                    job.model_dump_json(),
                ),
            )
        return job

    def get_sync(self, job_id: str) -> Job | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return Job.model_validate(json.loads(row["payload"])) if row else None

    def recent_sync(self, limit: int = 20) -> list[Job]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [Job.model_validate(json.loads(r["payload"])) for r in rows]

    def count_since_sync(self, owner: str, since: datetime) -> int:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload FROM jobs WHERE created_at >= ? ORDER BY created_at DESC",
                (since.isoformat(),),
            ).fetchall()
        return sum(1 for r in rows if json.loads(r["payload"]).get("owner", "") == owner)

    def recent_for_sync(self, owner: str | None, limit: int = 20) -> list[Job]:
        """Newest jobs; ``owner=None`` means every owner (admins)."""
        if owner is None:
            return self.recent_sync(limit)
        out: list[Job] = []
        for job in self.recent_sync(limit=500):
            if job.owner == owner:
                out.append(job)
                if len(out) >= limit:
                    break
        return out

    def add_flag_sync(self, job_id: str, owner: str, fact: str, note: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO flags (job_id, owner, fact, note, created_at) VALUES (?,?,?,?,?)",
                (job_id, owner, fact, note, utcnow().isoformat()),
            )
            return int(cur.lastrowid)

    def flags_sync(self, status: str | None = "open") -> list[dict]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM flags WHERE status = ? ORDER BY id DESC", (status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM flags ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    def resolve_flag_sync(self, flag_id: int, status: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE flags SET status = ? WHERE id = ?", (status, flag_id))
            return cur.rowcount > 0

    def reset_running_sync(self) -> int:
        """On startup, jobs left mid-flight by a restart are failures, not ghosts."""
        stale = [
            job
            for job in self.recent_sync(limit=200)
            if job.state not in (JobState.DONE, JobState.FAILED)
        ]
        for job in stale:
            job.state = JobState.FAILED
            job.error = "Interrupted by a server restart. Run it again."
            self.save_sync(job)
        return len(stale)

    # --- async wrappers used by the API --------------------------------- #

    async def save(self, job: Job) -> Job:
        return await asyncio.to_thread(self.save_sync, job)

    async def get(self, job_id: str) -> Job | None:
        return await asyncio.to_thread(self.get_sync, job_id)

    async def recent(self, limit: int = 20) -> list[Job]:
        return await asyncio.to_thread(self.recent_sync, limit)

    async def recent_for(self, owner: str | None, limit: int = 20) -> list[Job]:
        return await asyncio.to_thread(self.recent_for_sync, owner, limit)

    async def count_since(self, owner: str, since: datetime) -> int:
        return await asyncio.to_thread(self.count_since_sync, owner, since)

    async def add_flag(self, job_id: str, owner: str, fact: str, note: str) -> int:
        return await asyncio.to_thread(self.add_flag_sync, job_id, owner, fact, note)

    async def flags(self, status: str | None = "open") -> list[dict]:
        return await asyncio.to_thread(self.flags_sync, status)

    async def resolve_flag(self, flag_id: int, status: str) -> bool:
        return await asyncio.to_thread(self.resolve_flag_sync, flag_id, status)
