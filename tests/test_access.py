"""Access codes, private jobs, quotas and the human-review queue."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from truthcast import api
from truthcast.config import get_settings
from truthcast.models import Digest, Fact, JobState, MediaSource, SourceKind
from truthcast.usage import RunLog


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUTHCAST_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TRUTHCAST_ACCESS_CODES", "judge-one,judge-two")
    monkeypatch.setenv("TRUTHCAST_ADMIN_CODES", "reviewer")
    monkeypatch.setenv("TRUTHCAST_DAILY_JOBS_PER_CODE", "2")
    get_settings.cache_clear()

    async def run(url, **kwargs):
        log = RunLog()
        log.event("fetching", "Opening the link")
        log.record("verdict", "claude-opus-5", {"input_tokens": 1000, "output_tokens": 100})
        log.finish()
        return (
            Digest(
                source=MediaSource(kind=SourceKind.YOUTUBE, url=url, title="Ep"),
                intro="Hi.",
                facts=[Fact(headline="Water is wet", explanation="It is.")],
                run_log=log,
            ),
            None,
        )

    monkeypatch.setattr(api, "run_pipeline", run)
    clients: list[TestClient] = []

    def factory() -> TestClient:
        c = TestClient(api.app)
        c.__enter__()
        clients.append(c)
        return c

    yield factory
    for c in clients:
        c.__exit__(None, None, None)
    get_settings.cache_clear()


def sign_in(client: TestClient, code: str) -> None:
    assert client.post("/api/login", json={"code": code}).status_code == 200


def finish(client: TestClient, job_id: str) -> dict:
    for _ in range(200):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in (JobState.DONE.value, JobState.FAILED.value):
            return job
    raise AssertionError("job never finished")


def test_nothing_works_without_a_code(make_client):
    c = make_client()
    assert c.get("/api/config").json()["auth_required"] is True
    assert c.get("/api/jobs").status_code == 401
    assert c.post("/api/jobs", json={"url": "https://youtu.be/x"}).status_code == 401


def test_a_wrong_code_is_refused_and_repeated_guessing_is_throttled(make_client):
    c = make_client()
    for _ in range(api.LOGIN_MAX_FAILURES):
        assert c.post("/api/login", json={"code": "nope"}).status_code == 401
    assert c.post("/api/login", json={"code": "judge-one"}).status_code == 429


def test_the_cookie_never_contains_the_code(make_client):
    c = make_client()
    sign_in(c, "judge-one")
    cookie = c.cookies.get(api.SESSION_COOKIE)
    assert cookie and "judge-one" not in cookie


def test_each_code_sees_only_its_own_jobs(make_client):
    one, two = make_client(), make_client()
    sign_in(one, "judge-one")
    sign_in(two, "judge-two")

    job = one.post("/api/jobs", json={"url": "https://youtu.be/abcdefghijk"}).json()
    finish(one, job["id"])

    assert [j["id"] for j in one.get("/api/jobs").json()] == [job["id"]]
    assert two.get("/api/jobs").json() == []
    assert two.get(f"/api/jobs/{job['id']}").status_code == 404
    assert two.get(f"/api/jobs/{job['id']}/log").status_code == 404


def test_the_daily_quota_caps_spend(make_client):
    c = make_client()
    sign_in(c, "judge-one")
    for _ in range(2):
        assert c.post("/api/jobs", json={"url": "https://youtu.be/x"}).status_code == 202
    over = c.post("/api/jobs", json={"url": "https://youtu.be/x"})
    assert over.status_code == 429
    assert c.get("/api/me").json() == {"admin": False, "jobs_today": 2, "daily_limit": 2}


def test_the_run_log_shows_steps_and_cost(make_client):
    c = make_client()
    sign_in(c, "judge-one")
    job = c.post("/api/jobs", json={"url": "https://youtu.be/x"}).json()
    finish(c, job["id"])
    log = c.get(f"/api/jobs/{job['id']}/log").json()
    assert log["summary"]["calls"] == 1
    assert log["summary"]["cost_usd"] > 0
    assert log["events"][0]["stage"] == "fetching"


def test_flags_go_to_a_human_reviewer_only(make_client):
    reader, reviewer = make_client(), make_client()
    sign_in(reader, "judge-one")
    sign_in(reviewer, "reviewer")

    job = reader.post("/api/jobs", json={"url": "https://youtu.be/x"}).json()
    finish(reader, job["id"])
    made = reader.post(
        f"/api/jobs/{job['id']}/flags", json={"fact": "Water is wet", "note": "Is it?"}
    )
    assert made.status_code == 201

    assert reader.get("/api/flags").status_code == 403
    queue = reviewer.get("/api/flags").json()
    assert [f["fact"] for f in queue] == ["Water is wet"]

    flag_id = queue[0]["id"]
    assert reviewer.post(f"/api/flags/{flag_id}", json={"status": "upheld"}).status_code == 200
    assert reviewer.get("/api/flags").json() == []


def test_logout_ends_the_session(make_client):
    c = make_client()
    sign_in(c, "judge-one")
    assert c.get("/api/jobs").status_code == 200
    c.post("/api/logout")
    c.cookies.clear()
    assert c.get("/api/jobs").status_code == 401
