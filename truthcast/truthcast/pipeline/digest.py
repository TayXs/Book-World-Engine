"""The whole run: link in, verified digest out."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from ..config import Settings, get_settings
from ..ingest import fetch_transcript
from ..llm import ClaudeClient
from ..models import Assessment, Digest, JobState, MediaSource, Transcript
from .claims import extract_claims
from .explain import write_digest
from .gate import partition
from .guard import count_injection_lines
from .research import verify_all

log = logging.getLogger(__name__)

Progress = Callable[[JobState, str, float], Awaitable[None] | None]


async def _report(
    on_progress: Progress | None,
    state: JobState,
    message: str,
    pct: float,
    client: ClaudeClient | None = None,
):
    if client is not None:
        client.log.event(state.value, message)
    if on_progress is None:
        return
    result = on_progress(state, message, pct)
    if result is not None:
        await result


async def build_digest(
    transcript: Transcript,
    *,
    client: ClaudeClient,
    settings: Settings,
    interests: list[str] | None = None,
    on_progress: Progress | None = None,
    language: str = "en",
) -> Digest:
    """Everything after the transcript exists - the part worth testing offline."""
    source: MediaSource = transcript.source

    injections = count_injection_lines(transcript)
    if injections:
        client.log.event(
            "guard",
            f"{injections} line(s) in the source tried to instruct the AI - ignored",
        )

    await _report(
        on_progress, JobState.EXTRACTING, "Finding the checkable claims", 0.4, client
    )
    claims = await extract_claims(client, transcript, settings)
    log.info("extracted %s claims from %s", len(claims), source.title)
    client.log.event("extract", f"{len(claims)} checkable claims found")

    if not claims:
        digest = await write_digest(
            client,
            source,
            [],
            settings,
            interests=interests,
            examined=0,
            dropped={},
            language=language,
        )
        return _finish(digest, client, injections)

    await _report(
        on_progress,
        JobState.RESEARCHING,
        f"Checking {len(claims)} claims against real sources",
        0.45,
        client,
    )

    async def claim_done(done: int, total: int, assessment: Assessment) -> None:
        client.log.event(
            "verdict",
            f"{assessment.claim.id}: {assessment.verdict.value} "
            f"({assessment.confidence:.2f}, {len(assessment.evidence)} sources) - "
            f"{assessment.claim.text[:90]}",
        )
        await _report(
            on_progress,
            JobState.RESEARCHING,
            f"Checked {done} of {total}: {assessment.verdict.value.replace('_', ' ')}",
            0.45 + 0.4 * (done / max(1, total)),
        )

    assessments = await verify_all(
        client, claims, source, settings, on_done=claim_done
    )

    kept, dropped = partition(assessments, settings)
    log.info("%s of %s claims cleared the bar", len(kept), len(assessments))
    client.log.event(
        "gate",
        f"{len(kept)} of {len(assessments)} cleared the bar; dropped: "
        + (", ".join(f"{n} x {why}" for why, n in dropped.items()) or "none"),
    )

    await _report(
        on_progress,
        JobState.WRITING,
        f"{len(kept)} of {len(assessments)} claims held up - writing it up",
        0.88,
        client,
    )
    digest = await write_digest(
        client,
        source,
        kept,
        settings,
        interests=interests,
        examined=len(assessments),
        dropped=dropped,
        language=language,
    )
    return _finish(digest, client, injections)


def _finish(digest: Digest, client: ClaudeClient, injections: int) -> Digest:
    client.log.finish()
    digest.injection_attempts = injections
    digest.run_log = client.log
    return digest


async def run(
    url: str,
    *,
    interests: list[str] | None = None,
    speak: bool = False,
    on_progress: Progress | None = None,
    client: ClaudeClient | None = None,
    settings: Settings | None = None,
    language: str = "en",
) -> tuple[Digest, Path | None]:
    settings = settings or get_settings()
    client = client or ClaudeClient(settings)

    await _report(on_progress, JobState.FETCHING, "Opening the link", 0.05, client)

    async def ingest_progress(message: str, pct: float) -> None:
        state = JobState.TRANSCRIBING if pct > 0.18 else JobState.FETCHING
        await _report(on_progress, state, message, pct)

    transcript = await fetch_transcript(url, on_progress=ingest_progress)
    log.info(
        "transcript: %s segments, origin=%s, %s",
        len(transcript.segments),
        transcript.origin,
        transcript.source.title,
    )
    client.log.event(
        "transcript",
        f"{len(transcript.segments)} segments via {transcript.origin} "
        f"({transcript.language}) - {transcript.source.title}",
    )

    digest = await build_digest(
        transcript,
        client=client,
        settings=settings,
        interests=interests,
        on_progress=on_progress,
        language=language,
    )

    audio_path: Path | None = None
    if speak and digest.audio_script:
        from ..tts import speak_text

        await _report(on_progress, JobState.SPEAKING, "Recording the audio", 0.95)
        audio_path = await speak_text(digest.audio_script, settings=settings)

    if digest.run_log is not None:
        digest.run_log.finish()  # include TTS time
    await _report(on_progress, JobState.DONE, "Ready", 1.0)
    return digest, audio_path
