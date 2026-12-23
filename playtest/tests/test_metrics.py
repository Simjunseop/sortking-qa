"""Tests are independent of the original SortKing database and account code."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sk_insights.integration import build_app, decorate
from sk_insights.service import COOKIE, COOKIE_LIFE, KST, make_router

KEY = "unit-test-placeholder-key-only"
HEADERS = {"X-Analytics-Key": KEY}
C = "/analytics/consent"
A = "/analytics/attempts"
S = "/analytics/summary"
FINISH = {"outcome": "clear", "seconds": 100, "hints": 2, "moves": 38, "undos": 1}


def enroll(client):
    result = client.post(C, json={"agreed": True})
    assert result.status_code == 200 and result.json()["enabled"]
    return result


def attempt(stage=1):
    return {"stage": stage, "attempt_id": str(uuid4())}


def end(body):
    return A + "/" + body["attempt_id"] + "/finish"


def summary(c, days=7):
    result = c.get(S, params={"days": days}, headers=HEADERS)
    assert result.status_code == 200
    return result.json()


@pytest.fixture
def env(tmp_path):
    now = [int(datetime(2026, 12, 21, 23, 59, 59, tzinfo=KST).timestamp())]
    db = tmp_path / "stats.db"
    app = FastAPI()
    app.include_router(make_router(db, KEY, lambda: now[0]))
    with TestClient(app) as c:
        yield SimpleNamespace(c=c, app=app, db=db, now=now)


def test_empty_report(env):
    s = summary(env.c)
    assert s["totals"]["attempts"] == 0 and s["stages"] == []
    assert s["totals"]["clear_rate"] is None and s["totals"]["avg_clear_s"] is None
    assert len(s["daily"]) == 7 and all(d["attempts"] == 0 for d in s["daily"])


def test_opt_in_required(env):
    c = env.c
    assert c.get(C).json() == {"enabled": False, "epoch": None}
    assert not c.cookies
    body = attempt()
    assert c.post(A, json=body).status_code == 403
    assert c.put(end(body), json=FINISH).status_code == 403
    assert c.post(C, json={"agreed": False}).status_code == 422
    assert c.post(C, json={"agreed": "true"}).status_code == 422


def test_cookie_scope_and_repeat_consent(env):
    with TestClient(env.app, base_url="https://testserver") as c:
        r = enroll(c)
        cookie = r.headers["set-cookie"].lower()
        for attr in ["httponly", "secure", "samesite=strict", "path=/analytics", "max-age=2592000"]:
            assert attr in cookie
        assert enroll(c).json() == r.json() == c.get(C).json()
        with closing(sqlite3.connect(env.db)) as db:
            key = db.execute("SELECT browser FROM sk_browsers").fetchone()[0]
            assert len(key) == 64 and key != c.cookies.get(COOKIE)


def test_summary_authorization_and_range(env):
    assert env.c.get(S).status_code == 403
    assert env.c.get(S, headers={"X-Analytics-Key": "wrong"}).status_code == 403
    assert env.c.get(S + "?days=365", headers=HEADERS).status_code == 422
    for days in (7, 14, 30):
        assert len(summary(env.c, days)["daily"]) == days


@pytest.mark.parametrize("stage", [0, 61, "1", True, 1.5])
def test_stage_rejected(env, stage):
    enroll(env.c)
    assert env.c.post(A, json=attempt(stage)).status_code == 422


@pytest.mark.parametrize("stage", [1, 60])
def test_stage_boundary(env, stage):
    c = env.c
    enroll(c)
    assert c.post(A, json=attempt(stage)).status_code == 201
    assert summary(c)["stages"][0]["stage"] == stage
    assert summary(c)["totals"]["unfinished"] == 1


def test_unknown_fields_and_invalid_ids(env):
    c = env.c
    enroll(c)
    assert c.post(A, json={**attempt(), "username": "not-allowed"}).status_code == 422
    assert c.post(A, json={"attempt_id": "invalid", "stage": 1}).status_code == 422
    assert c.put(end(attempt()), json=FINISH).status_code == 404


@pytest.mark.parametrize(
    "invalid",
    [
        {"seconds": -1},
        {"seconds": 604801},
        {"moves": True},
        {"undos": 1000001},
        {"hints": "2"},
        {"outcome": "failed"},
    ],
)
def test_reject_bad_finish(env, invalid):
    c = env.c
    enroll(c)
    body = attempt()
    c.post(A, json=body)
    assert c.put(end(body), json={**FINISH, **invalid}).status_code == 422
    assert summary(c)["totals"]["unfinished"] == 1


def test_idempotent_start_and_finish(env):
    c = env.c
    enroll(c)
    b = attempt(5)
    assert c.post(A, json=b).status_code == 201
    assert c.post(A, json=b).status_code == 200
    assert c.post(A, json={**b, "stage": 6}).status_code == 409
    assert c.put(end(b), json=FINISH).status_code == 200
    assert c.put(end(b), json=FINISH).status_code == 200
    assert c.put(end(b), json={**FINISH, "seconds": 101}).status_code == 409
    assert c.put(end(b), json={**FINISH, "outcome": "switch"}).status_code == 409
    assert c.post(A, json=b).status_code == 200
    total = summary(c)["totals"]
    assert total["attempts"] == total["clears"] == 1
    assert total["avg_clear_s"] == 100 and total["clear_rate"] == 100


def test_isolated_owner_and_withdrawal(env):
    c = env.c
    enroll(c)
    b = attempt()
    c.post(A, json=b)
    with TestClient(env.app) as other:
        enroll(other)
        assert other.put(end(b), json=FINISH).status_code == 404
        assert other.post(A, json=b).status_code == 409
        assert other.post(A, json=attempt(2)).status_code == 201
        assert summary(c)["totals"]["visitors"] == 2
        assert c.delete(C).status_code == 200
        assert not c.get(C).json()["enabled"]
        assert c.delete(C).status_code == 200
        s = summary(c)
        assert s["totals"]["attempts"] == 1 and s["stages"][0]["stage"] == 2
        assert other.get(C).json()["enabled"]


def test_kst_midnight_and_mixed_outcomes(env):
    c = env.c
    enroll(c)
    a = attempt(4)
    c.post(A, json=a)
    env.now[0] += 1
    c.put(end(a), json=FINISH)
    for outcome in ["clear", "restart", "switch", None]:
        b = attempt(3)
        c.post(A, json=b)
        if outcome:
            c.put(end(b), json={**FINISH, "seconds": 20, "hints": 0, "outcome": outcome})
    s = summary(c)
    assert s["totals"] == {
        "attempts": 5,
        "visitors": 1,
        "returning": 1,
        "clears": 2,
        "restarts": 1,
        "switches": 1,
        "unfinished": 1,
        "clear_rate": 40.0,
        "buffer_attempts": 0,
        "batch_attempts": 0,
        "batch_clears": 0,
        "buffer_moves": 0,
        "batch_presses": 0,
        "avg_clear_s": 60.0,
        "avg_hints": 1.0,
    }
    assert s["daily"][-2] == {"day": "2026-12-21", "attempts": 1, "clears": 1}
    assert s["daily"][-1] == {"day": "2026-12-22", "attempts": 4, "clears": 1}
    assert [r["stage"] for r in s["stages"]] == [3, 4]
    assert s["stages"][0]["clear_rate"] == 25 and s["stages"][0]["avg_clear_s"] == 20
    env.now[0] += 6 * 86400
    assert summary(c)["totals"]["attempts"] == 4
    assert summary(c, 14)["totals"]["attempts"] == 5


def test_expiry_cleanup(env):
    c = env.c
    enroll(c)
    c.post(A, json=attempt())
    env.now[0] += COOKIE_LIFE
    assert not c.get(C).json()["enabled"]
    assert c.post(A, json=attempt()).status_code == 403
    assert summary(c, 30)["totals"]["attempts"] == 0
    with closing(sqlite3.connect(env.db)) as db:
        assert db.execute("SELECT count(*) FROM sk_attempts").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM sk_browsers").fetchone()[0] == 0


def test_concurrent_start_and_finish(env):
    c = env.c
    enroll(c)
    body = attempt()
    with ThreadPoolExecutor(max_workers=10) as pool:
        starts = list(pool.map(lambda _: c.post(A, json=body).status_code, range(10)))
        finishes = list(pool.map(lambda _: c.put(end(body), json=FINISH).status_code, range(10)))
    assert starts.count(201) == 1 and starts.count(200) == 9
    assert finishes == [200] * 10
    assert summary(c)["totals"]["clears"] == 1
    with closing(sqlite3.connect(env.db)) as db:
        assert db.execute("SELECT count(*) FROM sk_attempts").fetchone()[0] == 1


def test_limit_allows_replay(env):
    c = env.c
    enroll(c)
    for i in range(60):
        last = attempt(i + 1)
        assert c.post(A, json=last).status_code == 201
    assert c.post(A, json=last).status_code == 200
    assert c.post(A, json=attempt()).status_code == 429
    env.now[0] += 60
    assert c.post(A, json=attempt()).status_code == 201


def test_reject_db_collision_and_bad_secret(tmp_path):
    path = tmp_path / "existing.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        make_router(path, KEY)
    with pytest.raises(ValueError):
        make_router(tmp_path / "sortking.db", KEY)
    with pytest.raises(ValueError):
        make_router(tmp_path / "analytics.db", "short")
    with pytest.raises(ValueError):
        build_app(FastAPI(), tmp_path / "missing", path, KEY, game_db=path)
    assert path.read_bytes() == before


def test_refuse_unknown_html():
    with pytest.raises(ValueError):
        decorate("<html><head></head></html>")


@pytest.mark.parametrize(
    "invalid",
    [
        {"buffer_uses": -1},
        {"batch_adds": True},
        {"batch_clear": True},
        {"batch_adds": 2, "batch_clear": True, "outcome": "restart"},
    ],
)
def test_disallow_invalid_play_counters(env, invalid):
    c = env.c
    enroll(c)
    b = attempt()
    c.post(A, json=b).raise_for_status()
    assert c.put(end(b), json={**FINISH, **invalid}).status_code == 422
    assert summary(c)["totals"]["unfinished"] == 1


def test_play_counters_in_summary_and_replay(env):
    c = env.c
    enroll(c)
    for i, result in enumerate(["clear", "restart", "switch", None]):
        b = attempt(1 + i % 2)
        c.post(A, json=b).raise_for_status()
        if result:
            payload = {
                **FINISH,
                "outcome": result,
                "batch_clear": result == "clear",
                "batch_adds": 2,
                "buffer_uses": i,
            }
            for _ in range(2):
                c.put(end(b), json=payload).raise_for_status()
            assert c.put(end(b), json={**payload, "buffer_uses": 10}).status_code == 409
    report = summary(c)
    t = report["totals"]
    assert t["attempts"] == 4 and t["unfinished"] == 1
    assert t["buffer_attempts"] == 2 and t["buffer_moves"] == 3
    assert t["batch_attempts"] == 3 and t["batch_presses"] == 6
    assert t["batch_clears"] == 1
    assert report["stages"][0]["batch_clears"] == 1
    assert report["stages"][1]["batch_clears"] == 0


def test_keep_previous_measurements_untouched(tmp_path):
    path = tmp_path / "legacy.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE sk_attempts(attempt_id TEXT PRIMARY KEY)")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        make_router(path, KEY)
    assert before == path.read_bytes()
