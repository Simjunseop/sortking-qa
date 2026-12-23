"""Pseudonymous, attempt-level measurements. The game database is never queried here."""

import hashlib
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import UUID4, BaseModel, ConfigDict, Field, model_validator

KST = timezone(timedelta(hours=9))
COOKIE = "sk_measure_v3"
COOKIE_LIFE = 30 * 86400
DDL = """
CREATE TABLE IF NOT EXISTS sk_browsers(
    browser TEXT PRIMARY KEY, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sk_expiry ON sk_browsers(expires);
CREATE TABLE IF NOT EXISTS sk_attempts(
    attempt_id TEXT PRIMARY KEY,
    browser TEXT NOT NULL REFERENCES sk_browsers(browser) ON DELETE CASCADE,
    stage INTEGER NOT NULL CHECK(stage BETWEEN 1 AND 60),
    started_at INTEGER NOT NULL,
    outcome TEXT CHECK(outcome IN ('clear','restart','switch')),
    ended_at INTEGER,
    seconds INTEGER CHECK(seconds BETWEEN 0 AND 604800),
    moves INTEGER CHECK(moves BETWEEN 0 AND 1000000),
    hints INTEGER CHECK(hints BETWEEN 0 AND 1000000),
    undos INTEGER CHECK(undos BETWEEN 0 AND 1000000),
    buffer_uses INTEGER CHECK(buffer_uses BETWEEN 0 AND 1000000),
    batch_adds INTEGER CHECK(batch_adds BETWEEN 0 AND 1000000),
    batch_clear INTEGER CHECK(batch_clear IN (0,1)),
    CHECK ((outcome IS NULL AND ended_at IS NULL) OR
           (outcome IS NOT NULL AND ended_at IS NOT NULL AND seconds IS NOT NULL
            AND moves IS NOT NULL AND hints IS NOT NULL AND undos IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS sk_starts ON sk_attempts(started_at, stage);
CREATE INDEX IF NOT EXISTS sk_participant ON sk_attempts(browser, started_at);
"""


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Consent(Input):
    agreed: bool = Field(strict=True)


class Attempt(Input):
    attempt_id: UUID4
    stage: int = Field(ge=1, le=60, strict=True)


class Result(Input):
    outcome: Literal["clear", "restart", "switch"]
    seconds: int = Field(ge=0, le=604800, strict=True)
    moves: int = Field(ge=0, le=1_000_000, strict=True)
    hints: int = Field(ge=0, le=1_000_000, strict=True)
    undos: int = Field(ge=0, le=1_000_000, strict=True)
    buffer_uses: int = Field(default=0, ge=0, le=1_000_000, strict=True)
    batch_adds: int = Field(default=0, ge=0, le=1_000_000, strict=True)
    batch_clear: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def require_batch_for_batch_clear(self):
        if self.batch_clear and (self.outcome != "clear" or self.batch_adds == 0):
            raise ValueError("+10장으로 완료하려면 클리어 결과와 +10장 입력이 필요합니다.")
        return self


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def kst_day(ts):
    return datetime.fromtimestamp(ts, KST).date()


def midnight(ts, days):
    today = datetime.fromtimestamp(ts, KST).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((today - timedelta(days=days - 1)).timestamp())


@contextmanager
def connection(path, write=False):
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def collect_expired(db, now):
    db.execute("DELETE FROM sk_browsers WHERE expires <= ?", (now,))


def owner(request, db, now, required=True):
    token = request.cookies.get(COOKIE, "")
    key = digest(token)
    if (
        token
        and db.execute("SELECT 1 FROM sk_browsers WHERE browser=? AND expires>?", (key, now)).fetchone()
    ):
        return key
    if required:
        raise HTTPException(403, "플레이 분석 참여를 먼저 선택하세요.")


METRICS = """
    COUNT(*) AS attempts, COUNT(DISTINCT browser) AS visitors,
    COUNT(CASE WHEN outcome='clear' THEN 1 END) AS clears,
    COUNT(CASE WHEN outcome='restart' THEN 1 END) AS restarts,
    COUNT(CASE WHEN outcome='switch' THEN 1 END) AS switches,
    COUNT(CASE WHEN outcome IS NULL THEN 1 END) AS unfinished,
    COUNT(CASE WHEN buffer_uses>0 THEN 1 END) AS buffer_attempts,
    COUNT(CASE WHEN batch_adds>0 THEN 1 END) AS batch_attempts,
    COUNT(CASE WHEN batch_clear=1 THEN 1 END) AS batch_clears,
    COALESCE(SUM(buffer_uses),0) AS buffer_moves,
    COALESCE(SUM(batch_adds),0) AS batch_presses,
    ROUND(AVG(CASE WHEN outcome='clear' THEN seconds END),1) AS avg_clear_s,
    ROUND(AVG(CASE WHEN outcome='clear' THEN hints END),1) AS avg_hints,
    ROUND(100.0 * COUNT(CASE WHEN outcome='clear' THEN 1 END) / NULLIF(COUNT(*),0),1) AS clear_rate
"""
DAY = "date(started_at,'unixepoch','+9 hours')"


def measure(path, now, days):
    """All three views use one snapshot and the same start-time cohort."""
    since = midnight(now, days)
    query = " FROM sk_attempts WHERE started_at BETWEEN ? AND ?"
    args = (since, now)
    with connection(path) as db:
        totals = dict(db.execute("SELECT " + METRICS + query, args).fetchone())
        totals["returning"] = db.execute(
            "SELECT COUNT(*) FROM (SELECT browser"
            + query
            + " GROUP BY browser HAVING COUNT(DISTINCT "
            + DAY
            + ") >= 2)",
            args,
        ).fetchone()[0]
        stages = [
            dict(r)
            for r in db.execute(
                "SELECT stage, " + METRICS + query + " GROUP BY stage ORDER BY stage", args
            )
        ]
        by_day = {
            r["day"]: dict(r)
            for r in db.execute(
                "SELECT " + DAY + " AS day, COUNT(*) AS attempts, "
                "COUNT(CASE WHEN outcome='clear' THEN 1 END) AS clears" + query + " GROUP BY day",
                args,
            )
        }
    daily = []
    for i in range(days):
        d = str(kst_day(since) + timedelta(days=i))
        daily.append(by_day.get(d, {"day": d, "attempts": 0, "clears": 0}))
    return {
        "days": days,
        "start": str(kst_day(since)),
        "end": str(kst_day(now)),
        "totals": totals,
        "stages": stages,
        "daily": daily,
    }


def make_router(path, admin_key, clock=time.time):
    if not admin_key or len(admin_key) < 24 or not admin_key.isascii() or not admin_key.isprintable():
        raise ValueError("ANALYTICS_ADMIN_KEY must contain at least 24 printable ASCII characters")
    path = Path(path).resolve()
    if path.name.lower() == "sortking.db":
        raise ValueError("Use a separate analytics file")
    path.parent.mkdir(parents=True, exist_ok=True)
    with connection(path, write=True) as db:
        existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if existing - {"sk_browsers", "sk_attempts", "sqlite_sequence"}:
            raise ValueError("Unrelated tables found. Choose a new analytics file.")
        if "sk_attempts" in existing:
            columns = {row[1] for row in db.execute("PRAGMA table_info(sk_attempts)")}
            if not {"buffer_uses", "batch_adds", "batch_clear"}.issubset(columns):
                raise ValueError("이전 버전의 DB입니다. v0.3 전용 새 폴더를 지정하세요.")
        db.executescript(DDL)
        collect_expired(db, int(clock()))

    router = APIRouter(prefix="/analytics")

    @router.get("/consent")
    def consent_status(request: Request):
        with connection(path) as db:
            key = owner(request, db, int(clock()), required=False)
        return {"enabled": bool(key), "epoch": key[:16] if key else None}

    @router.post("/consent")
    def opt_in(data: Consent, request: Request, response: Response):
        if not data.agreed:
            raise HTTPException(422, "명시적인 참여 선택이 필요합니다.")
        now = int(clock())
        with connection(path, True) as db:
            collect_expired(db, now)
            key = owner(request, db, now, required=False)
            if key is None:
                token = secrets.token_urlsafe(32)
                key = digest(token)
                db.execute("INSERT INTO sk_browsers VALUES (?,?)", (key, now + COOKIE_LIFE))
                response.set_cookie(
                    COOKIE,
                    token,
                    max_age=COOKIE_LIFE,
                    path="/analytics",
                    secure=request.url.scheme == "https",
                    httponly=True,
                    samesite="strict",
                )
        return {"enabled": True, "epoch": key[:16]}

    @router.delete("/consent")
    def opt_out(request: Request, response: Response):
        # A separate action in the game explicitly confirms deletion.
        with connection(path, True) as db:
            db.execute(
                "DELETE FROM sk_browsers WHERE browser=?", (digest(request.cookies.get(COOKIE, "")),)
            )
        response.delete_cookie(COOKIE, path="/analytics", samesite="strict")
        return {"enabled": False}

    @router.post("/attempts", status_code=201)
    def start(body: Attempt, request: Request, response: Response):
        now = int(clock())
        attempt = str(body.attempt_id)
        with connection(path, True) as db:
            key = owner(request, db, now)
            old = db.execute(
                "SELECT browser, stage FROM sk_attempts WHERE attempt_id=?", (attempt,)
            ).fetchone()
            if old:
                if tuple(old) != (key, body.stage):
                    raise HTTPException(409, "다른 시도와 ID가 겹칩니다.")
                response.status_code = 200
            else:
                if (
                    db.execute(
                        "SELECT COUNT(*) FROM sk_attempts WHERE browser=? AND started_at>?",
                        (key, now - 60),
                    ).fetchone()[0]
                    >= 60
                ):
                    raise HTTPException(429, "잠시 뒤 다시 시도하세요.", headers={"Retry-After": "60"})
                db.execute(
                    "INSERT INTO sk_attempts(attempt_id,browser,stage,started_at) VALUES(?,?,?,?)",
                    (attempt, key, body.stage, now),
                )
        return {"attempt_id": attempt}

    @router.put("/attempts/{attempt_id}/finish")
    def finish(attempt_id: UUID4, body: Result, request: Request):
        now = int(clock())
        identity = str(attempt_id)
        result = (
            body.outcome,
            body.seconds,
            body.moves,
            body.hints,
            body.undos,
            body.buffer_uses,
            body.batch_adds,
            int(body.batch_clear),
        )
        with connection(path, True) as db:
            key = owner(request, db, now)
            row = db.execute(
                "SELECT outcome, seconds, moves, hints, undos, buffer_uses, batch_adds, batch_clear FROM sk_attempts "
                "WHERE attempt_id=? AND browser=?",
                (identity, key),
            ).fetchone()
            if not row:
                raise HTTPException(404, "시도 기록을 찾을 수 없습니다.")
            if row["outcome"] is None:
                db.execute(
                    "UPDATE sk_attempts SET outcome=?, seconds=?, moves=?, hints=?, undos=?, "
                    "buffer_uses=?, batch_adds=?, batch_clear=?, ended_at=? WHERE attempt_id=? AND browser=?",
                    (*result, now, identity, key),
                )
            elif tuple(row) != result:
                raise HTTPException(409, "이미 다른 결과로 종료된 시도입니다.")
        return {"outcome": body.outcome}

    @router.get("/summary")
    def summary(days: int = 7, x_analytics_key: str = Header(default="")):
        if not secrets.compare_digest(x_analytics_key.encode(), admin_key.encode()):
            raise HTTPException(403, "관리자 키를 확인하세요.")
        if days not in (7, 14, 30):
            raise HTTPException(422, "7, 14, 30일 중 하나를 선택하세요.")
        now = int(clock())
        with connection(path, True) as db:
            collect_expired(db, now)
        return measure(path, now, days)

    return router
