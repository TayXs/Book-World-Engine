"""The real page, behind an access code, showing an Arabic digest and its log."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time

import pytest

from tests.test_web_ui import chromium_path, free_port, playwright_api
from truthcast.config import get_settings
from truthcast.models import Digest, Evidence, Fact, Job, JobState, MediaSource, SourceKind
from truthcast.store import JobStore
from truthcast.usage import RunLog

SECRET = "test-secret"
CODE = "judge-ar"


def owner_for(code: str) -> str:
    return hmac.new(SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()[:24]


def seed_arabic(store: JobStore) -> None:
    log = RunLog()
    log.event("fetching", "Opening the link")
    log.event("guard", "1 line(s) in the source tried to instruct the AI - ignored")
    log.record("research", "claude-opus-5", {"input_tokens": 12000, "output_tokens": 900}, 4)
    log.record("verdict", "claude-opus-5", {"input_tokens": 3000, "output_tokens": 400})
    log.finish()
    source = MediaSource(kind=SourceKind.YOUTUBE, url="https://youtu.be/abcdefghijk",
                         title="حلقة عن الصحة", external_id="abcdefghijk")
    digest = Digest(
        source=source,
        language="ar",
        intro="هذه الحلقة كانت عن النوم.",
        facts=[Fact(headline="النوم يساعد الذاكرة", explanation="الدماغ يرتب اليوم أثناء النوم.",
                    confidence=0.9, sources=[Evidence(url="https://dha.gov.ae/a", title="DHA")])],
        audio_script="هذا ما ثبتت صحته.",
        claims_examined=4, claims_dropped=3, injection_attempts=1, run_log=log,
    )
    store.save_sync(Job(id="arabic000001", url=source.url, state=JobState.DONE,
                        progress=1.0, language="ar", owner=owner_for(CODE), digest=digest))
    # Someone else's job must never appear for this code.
    other = digest.model_copy(update={"source": source.model_copy(update={"title": "SECRET"})})
    store.save_sync(Job(id="other0000001", url=source.url, state=JobState.DONE,
                        owner=owner_for("someone-else"), digest=other))


@pytest.fixture
def server(tmp_path, monkeypatch):
    import uvicorn

    monkeypatch.setenv("TRUTHCAST_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TRUTHCAST_ACCESS_CODES", f"{CODE},someone-else")
    monkeypatch.setenv("TRUTHCAST_SESSION_SECRET", SECRET)
    get_settings.cache_clear()
    seed_arabic(JobStore(get_settings().db_path))

    from truthcast.api import app

    port = free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 20
    while not srv.started and time.time() < deadline:
        time.sleep(0.05)
    if not srv.started:
        pytest.skip("server did not start")
    yield f"http://127.0.0.1:{port}/"
    srv.should_exit = True
    thread.join(timeout=10)
    get_settings.cache_clear()


@pytest.fixture
def page(server):
    with playwright_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=chromium_path())
        except playwright_api.Error as exc:
            pytest.skip(f"chromium unavailable: {exc}")
        page = browser.new_page()
        page.errors = []
        page.on("pageerror", lambda exc: page.errors.append(str(exc)))
        page.goto(server, wait_until="networkidle")
        yield page
        browser.close()


def sign_in(page, code=CODE):
    page.fill("#code", code)
    page.click("#login-submit")
    page.wait_for_selector("#job-form:not(.hidden)")


def test_the_app_asks_for_a_code_first(page):
    assert page.is_visible("#login-form")
    assert not page.is_visible("#job-form")
    assert page.errors == []


def test_a_wrong_code_says_so(page):
    page.fill("#code", "wrong")
    page.click("#login-submit")
    page.wait_for_selector("#login-error:not(.hidden)")
    assert "not valid" in page.inner_text("#login-error")


def test_signed_in_users_see_only_their_own_history(page):
    sign_in(page)
    page.wait_for_selector("#history a[data-job]")
    history = page.inner_text("#history")
    assert "حلقة عن الصحة" in history and "SECRET" not in history
    assert "checks left today" in page.inner_text("#quota")


def test_an_arabic_digest_renders_right_to_left_with_its_audit_trail(page):
    sign_in(page)
    page.click("#history a[data-job]")
    page.wait_for_selector("#result:not(.hidden)")

    assert page.get_attribute("#result", "dir") == "rtl"
    assert "ثبتت صحته" in page.inner_text("#facts .tag")
    assert "tried to give the AI instructions" in page.inner_text("#guard-note")

    page.click("#run-log summary")
    summary = page.inner_text("#run-log-summary")
    assert "2 model calls" in summary and "4 web searches" in summary
    assert "research" in page.inner_text("#log-steps")
    assert "guard" in page.inner_text("#log-events")
    assert page.errors == []
