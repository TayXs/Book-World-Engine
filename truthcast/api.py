"""HTTP surface: submit a link, watch it work, read or hear the result."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .ingest.errors import IngestError
from .llm import LLMError
from .models import Job, JobRequest, JobState
from .pipeline import run as run_pipeline
from .store import JobStore
from .tts import TTSError

log = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
POLL_SECONDS = 1.0
SESSION_COOKIE = "tc_session"
OPEN_PATHS = {"/api/config", "/api/login", "/api/logout"}
LOGIN_WINDOW_SECONDS = 600
LOGIN_MAX_FAILURES = 8


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    store = JobStore(settings.db_path)
    stale = await asyncio.to_thread(store.reset_running_sync)
    if stale:
        log.info("marked %s interrupted job(s) as failed", stale)
    app.state.store = store
    app.state.settings = settings
    app.state.tasks = set()
    app.state.secret = (settings.session_secret or secrets.token_hex(32)).encode()
    app.state.login_failures = defaultdict(deque)
    yield
    for task in list(app.state.tasks):
        task.cancel()


app = FastAPI(title="Truthcast", version="0.1.0", lifespan=lifespan)


# --------------------------------------------------------------------------- #
# Access: who is asking, and are they allowed to?
#
# A shared access code per judge or pilot user. The cookie holds an HMAC of the
# code, never the code itself, and that same digest is the job owner - so jobs,
# logs and quotas are private to whoever holds the code.
# --------------------------------------------------------------------------- #


def _digest(code: str) -> str:
    return hmac.new(app.state.secret, code.encode(), hashlib.sha256).hexdigest()[:24]


def _identity(request: Request) -> tuple[str, bool] | None:
    """(owner, is_admin) for the caller, or None if they are not signed in."""
    settings: Settings = app.state.settings
    if not settings.auth_required:
        return "", True  # local development: one user, sees everything
    token = request.cookies.get(SESSION_COOKIE, "")
    if not token:
        return None
    for code in settings.admins:
        if hmac.compare_digest(token, _digest(code)):
            return token, True
    for code in settings.codes:
        if hmac.compare_digest(token, _digest(code)):
            return token, False
    return None


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in OPEN_PATHS:
        who = _identity(request)
        if who is None:
            return JSONResponse({"detail": "Sign in with your access code."}, status_code=401)
        request.state.owner, request.state.is_admin = who
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


class LoginRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)


@app.post("/api/login")
async def login(body: LoginRequest, request: Request) -> JSONResponse:
    settings: Settings = app.state.settings
    if not settings.auth_required:
        return JSONResponse({"ok": True})

    client = request.client.host if request.client else "?"
    failures: deque = app.state.login_failures[client]
    now = time.monotonic()
    while failures and now - failures[0] > LOGIN_WINDOW_SECONDS:
        failures.popleft()
    if len(failures) >= LOGIN_MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many attempts. Wait ten minutes.")

    code = body.code.strip()
    if not any(hmac.compare_digest(code, c) for c in settings.codes | settings.admins):
        failures.append(now)
        raise HTTPException(status_code=401, detail="That code is not valid.")

    response = JSONResponse({"ok": True})
    response.set_cookie(
        SESSION_COOKIE,
        _digest(code),
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=60 * 60 * 24 * 30,
    )
    return response


@app.post("/api/logout")
async def logout() -> JSONResponse:
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/api/me")
async def me(request: Request) -> dict:
    settings: Settings = app.state.settings
    used = await app.state.store.count_since(request.state.owner, _today())
    return {
        "admin": request.state.is_admin,
        "jobs_today": used,
        "daily_limit": None if request.state.is_admin else settings.daily_jobs_per_code,
    }


def _today() -> datetime:
    now = datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


@app.get("/api/config")
async def read_config(request: Request) -> dict:
    settings = app.state.settings
    return {
        "auth_required": settings.auth_required,
        "signed_in": _identity(request) is not None,
        "tts_provider": settings.tts_provider,
        "server_audio": settings.tts_provider != "browser",
        "min_confidence": settings.min_confidence,
        "min_independent_sources": settings.min_independent_sources,
        "include_corrections": settings.include_corrections,
        "target_reading_grade": settings.target_reading_grade,
    }


@app.post("/api/jobs", status_code=202)
async def create_job(body: JobRequest, request: Request) -> Job:
    url = body.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="Paste a link first.")
    if len(url) > 2_000:
        raise HTTPException(status_code=400, detail="That link is too long.")

    owner: str = request.state.owner
    if not request.state.is_admin:
        limit = app.state.settings.daily_jobs_per_code
        if await app.state.store.count_since(owner, _today()) >= limit:
            raise HTTPException(
                status_code=429,
                detail=f"This access code has used its {limit} checks for today.",
            )

    job = Job(
        id=uuid.uuid4().hex[:12],
        url=url,
        state=JobState.QUEUED,
        message="Queued",
        interests=[i.strip()[:60] for i in body.interests if i.strip()][:10],
        language=body.language,
        owner=owner,
    )
    await app.state.store.save(job)

    task = asyncio.create_task(_process(job.id, body.speak))
    app.state.tasks.add(task)
    task.add_done_callback(app.state.tasks.discard)
    return job


@app.get("/api/jobs")
async def list_jobs(request: Request, limit: int = 20) -> list[Job]:
    owner = None if request.state.is_admin else request.state.owner
    return await app.state.store.recent_for(owner, limit=min(limit, 100))


@app.get("/api/jobs/{job_id}")
async def read_job(job_id: str, request: Request) -> Job:
    return await _require(job_id, request)


@app.get("/api/jobs/{job_id}/log")
async def read_log(job_id: str, request: Request) -> dict:
    """Every step the agent took on this job, with tokens, searches and cost."""
    job = await _require(job_id, request)
    if not job.digest or not job.digest.run_log:
        raise HTTPException(status_code=409, detail="Not finished yet.")
    run_log = job.digest.run_log
    return {"summary": run_log.summary(), **run_log.model_dump(mode="json")}


class FlagRequest(BaseModel):
    fact: str = Field(min_length=1, max_length=500)
    note: str = Field(default="", max_length=2_000)


@app.post("/api/jobs/{job_id}/flags", status_code=201)
async def flag_fact(job_id: str, body: FlagRequest, request: Request) -> dict:
    """A reader thinks a fact is wrong. It goes to a human, not back to the model."""
    await _require(job_id, request)
    flag_id = await app.state.store.add_flag(
        job_id, request.state.owner, body.fact.strip(), body.note.strip()
    )
    return {"id": flag_id, "status": "open"}


@app.get("/api/flags")
async def list_flags(request: Request, status: str | None = "open") -> list[dict]:
    _require_admin(request)
    return await app.state.store.flags(status or None)


class FlagResolution(BaseModel):
    status: str = Field(pattern="^(upheld|rejected|open)$")


@app.post("/api/flags/{flag_id}")
async def resolve_flag(flag_id: int, body: FlagResolution, request: Request) -> dict:
    _require_admin(request)
    if not await app.state.store.resolve_flag(flag_id, body.status):
        raise HTTPException(status_code=404, detail="No such flag.")
    return {"id": flag_id, "status": body.status}


def _require_admin(request: Request) -> None:
    if not request.state.is_admin:
        raise HTTPException(status_code=403, detail="Reviewers only.")


@app.get("/api/jobs/{job_id}/script", response_class=PlainTextResponse)
async def read_script(job_id: str, request: Request) -> str:
    job = await _require(job_id, request)
    if not job.digest:
        raise HTTPException(status_code=409, detail="Not finished yet.")
    return job.digest.audio_script


@app.get("/api/jobs/{job_id}/audio")
async def read_audio(job_id: str, request: Request) -> FileResponse:
    job = await _require(job_id, request)
    if not job.audio_path or not Path(job.audio_path).exists():
        raise HTTPException(
            status_code=404,
            detail="No audio file for this job - the browser voice speaks it instead.",
        )
    return FileResponse(job.audio_path, media_type="audio/mpeg", filename=f"{job_id}.mp3")


@app.get("/api/jobs/{job_id}/events")
async def stream_events(job_id: str, request: Request) -> StreamingResponse:
    await _require(job_id, request)

    async def events():
        last = None
        while True:
            job = await app.state.store.get(job_id)
            if job is None:
                break
            snapshot = (job.state, round(job.progress, 3), job.message)
            if snapshot != last:
                last = snapshot
                payload = {
                    "state": job.state.value,
                    "progress": job.progress,
                    "message": job.message,
                    "error": job.error,
                }
                yield f"data: {json.dumps(payload)}\n\n"
            if job.state in (JobState.DONE, JobState.FAILED):
                break
            await asyncio.sleep(POLL_SECONDS)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _require(job_id: str, request: Request) -> Job:
    job = await app.state.store.get(job_id)
    # Someone else's job is reported as missing, not forbidden: no probing ids.
    if job is None or not (request.state.is_admin or job.owner == request.state.owner):
        raise HTTPException(status_code=404, detail="No such job.")
    return job


async def _process(job_id: str, speak: bool) -> None:
    store: JobStore = app.state.store
    settings = app.state.settings

    async def on_progress(state: JobState, message: str, progress: float) -> None:
        job = await store.get(job_id)
        if job is None:
            return
        job.state, job.message, job.progress = state, message, progress
        await store.save(job)

    try:
        job = await store.get(job_id)
        if job is None:
            return
        digest, audio_path = await run_pipeline(
            job.url,
            interests=job.interests,
            speak=speak,
            on_progress=on_progress,
            settings=settings,
            language=job.language,
        )
        job = await store.get(job_id) or job
        job.digest = digest
        job.audio_path = str(audio_path) if audio_path else None
        job.state = JobState.DONE
        job.progress = 1.0
        job.message = "Ready"
        await store.save(job)
    except (IngestError, LLMError, TTSError) as exc:
        await _fail(store, job_id, str(exc))
    except asyncio.CancelledError:
        await _fail(store, job_id, "Cancelled.")
        raise
    except Exception as exc:  # the job must always reach a final state
        log.exception("job %s crashed", job_id)
        await _fail(store, job_id, f"Unexpected error: {exc}")


async def _fail(store: JobStore, job_id: str, message: str) -> None:
    job = await store.get(job_id)
    if job is None:
        return
    job.state = JobState.FAILED
    job.error = message
    job.message = "Failed"
    await store.save(job)


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
