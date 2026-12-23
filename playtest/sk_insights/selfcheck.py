"""Repeatable local verification. No pytest, httpx or installed browser required."""

import json
import platform
import secrets
import socket
import sqlite3
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from uuid import uuid4

import uvicorn
from argon2 import PasswordHasher


def require(test, what):
    if not test:
        raise RuntimeError("FAIL | " + what)


def account_checks(post, game_db, password):
    """Only use this function with a temporary, freshly created test DB."""

    def user(name):
        return {"username": name, "password": password}

    with closing(sqlite3.connect(game_db)) as db:
        require(
            not db.execute("SELECT 1 FROM users LIMIT 1").fetchone(), "검증 전용 빈 DB가 필요합니다."
        )
        for name in ("qa04", "qa005"):
            db.execute(
                "INSERT INTO users(username,password_hash) VALUES(?,?)",
                (name, PasswordHasher().hash(password)),
            )
        db.commit()
    codes = [post("/login", user(name)) for name in ("qa04", "qa005")]
    codes += [post("/register", user(name)) for name in ("qa04", "qa005", "tester", "tester")]
    require(codes == [200, 200, 422, 422, 201, 409], f"계정 호환성 {codes}")
    require(post("/login", user("noone")) == 401, "없는 계정 로그인")
    print("PASS | 기존 4·5자 로그인 200 / 200, 신규 가입 422 / 422, 6자 가입 201, 중복 409")
    start = threading.Barrier(10, timeout=20)

    def submit(_):
        start.wait()
        return post("/register", user("sameUser"))

    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = Counter(pool.map(submit, range(10)))
    with closing(sqlite3.connect(game_db)) as db:
        count = db.execute("SELECT count(*) FROM users WHERE username='sameUser'").fetchone()[0]
    require(
        codes == Counter({201: 1, 409: 9}) and count == 1,
        f"동일 아이디 동시 가입 {dict(codes)}, DB {count}행",
    )
    print("PASS | 동일 아이디 동시 가입 10건 → 201 × 1, 409 × 9, 500 × 0, DB 1행")


def check_app(app, state, key):
    print("\nSortKing v0.3.2  |  임시 DB 검증  |  Python " + platform.python_version())
    # The OS chooses an unused port. Bind before starting Uvicorn to avoid a race.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = "http://127.0.0.1:" + str(sock.getsockname()[1])
        config = uvicorn.Config(app, access_log=False, log_level="error", proxy_headers=False)
        server = uvicorn.Server(config)
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and time.monotonic() < deadline and worker.is_alive():
                time.sleep(0.05)
            require(server.started, "검증용 서버 시작")
            _run(host, Path(state), key)
        finally:
            server.should_exit = True
            worker.join(10)
    print("PASS | 전체 검사 완료. 실습용 계정과 분석 기록은 바뀌지 않습니다.")


def _run(host, state, key):
    cookies = CookieJar()

    def call(path, method="GET", body=None, admin=False):
        headers = {"X-Analytics-Key": key} if admin else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode() if body is not None else None
        req = Request(host + path, data=data, method=method, headers=headers)
        client = build_opener(ProxyHandler({}), HTTPCookieProcessor(cookies))
        try:
            with client.open(req, timeout=40) as response:
                return response.status, response.read()
        except HTTPError as exc:
            with exc:
                return exc.code, exc.read()

    require(call("/health")[0] == 200, "게임 서버 연결")
    require(b"/analytics/tracker.js" in call("/game")[1], "분석 스크립트 연결")
    require(
        call("/analytics/dashboard")[0] == call("/analytics/tracker.js")[0] == 200,
        "대시보드와 스크립트 응답",
    )
    print("PASS | 게임, 대시보드, 분석 스크립트 응답")
    account_checks(
        lambda path, body: call(path, "POST", body)[0], state / "playtest.db", secrets.token_urlsafe(18)
    )

    def totals():
        code, response = call("/analytics/summary", admin=True)
        require(code == 200, "키 인증")
        return json.loads(response)["totals"]

    attempt = "/analytics/attempts"
    body = {"attempt_id": str(uuid4()), "stage": 1}
    finish = attempt + "/" + body["attempt_id"] + "/finish"
    outcome = {
        "outcome": "restart",
        "seconds": 14,
        "moves": 3,
        "hints": 0,
        "undos": 0,
        "buffer_uses": 1,
        "batch_adds": 2,
        "batch_clear": False,
    }
    require(call("/analytics/summary")[0] == 403, "관리자 키 없이 조회 차단")
    require(call(attempt, "POST", body)[0] == 403, "참여 전 수집 차단")
    require(call("/analytics/consent", "POST", {"agreed": True})[0] == 200, "분석 참여")
    require(call(attempt, "POST", body)[0] == 201, "시작")
    require(call(attempt, "POST", body)[0] == 200 and totals()["unfinished"] == 1, "시작 중복")
    require(call(finish, "PUT", outcome)[0] == 200, "재시작 기록")
    require(call(finish, "PUT", outcome)[0] == 200, "재시작 재전송")
    t = totals()
    require(t["attempts"] == t["restarts"] == 1 and t["unfinished"] == 0, "집계")
    require(
        t["buffer_attempts"] == 1 and t["batch_attempts"] == 1 and t["batch_clears"] == 0, "플레이 지표"
    )
    print("PASS | 보관함 사용 시도 1건, +10장 사용 시도 1건")
    print("PASS | 분석 참여, 중복 요청, 재시작 1회, 미종료 0회")
    require(
        call("/analytics/consent", "DELETE")[0] == 200 and totals()["attempts"] == 0, "분석 기록 삭제"
    )
    with closing(sqlite3.connect(state / "playtest.db")) as db:
        require(
            db.execute("SELECT count(*) FROM users").fetchone()[0] == 4,
            "분석 기록 삭제 시 게임 DB 유지",
        )
    print("PASS | 분석 참여 해제 후 시도 0건, 게임 계정 4개 유지")
