
import os
import sqlite3
import jwt

from pathlib import Path
from contextlib import closing
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from database import DB_PATH, init_db

init_db()

app = FastAPI(title="SortKing API", version="0.2.0")

password_hasher = PasswordHasher()
security = HTTPBearer(auto_error=False)

SECRET_KEY = os.environ["SORTKING_JWT_SECRET"]
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 30

class RegisterRequest(BaseModel):
    username: str = Field(
        min_length=6,
        max_length=20,
        pattern=r"^[a-zA-Z0-9_]+$"
    )
    password: str = Field(
        min_length=8,
        max_length=64
    )

class LoginRequest(BaseModel):
    username: str = Field(
        min_length=4,
        max_length=20,
        pattern=r"^[a-zA-Z0-9_]+$"
    )
    password: str = Field(
        min_length=8,
        max_length=64
    )

# 서버 기본 응답
@app.get("/")
def home():
    return {"message": "정렬왕 서버 실행 성공"}


# 서버 상태 확인
@app.get("/health")
def health():
    return {"status": "ok"}


# 회원가입
@app.post("/register", status_code=201)
def register(user: RegisterRequest):

    password_hash = password_hasher.hash(user.password)

    with closing(sqlite3.connect(DB_PATH)) as conn:

        cursor = conn.execute(
            """
            INSERT INTO users (username, password_hash)
            VALUES (?, ?)
            ON CONFLICT(username) DO NOTHING
            """,
            (user.username, password_hash)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=409,
                detail="이미 존재하는 아이디입니다."
            )

        user_id = cursor.lastrowid
        conn.commit()

    return {
        "message": "회원가입 성공",
        "user_id": user_id,
        "username": user.username
    }


# 로그인
@app.post("/login")
def login(user: LoginRequest):

    with closing(sqlite3.connect(DB_PATH)) as conn:
        result = conn.execute(
            """
            SELECT id, username, password_hash
            FROM users
            WHERE username = ?
            """,
            (user.username,)
        ).fetchone()

    if result is None:
        raise HTTPException(
            status_code=401,
            detail="아이디 또는 비밀번호가 일치하지 않습니다."
        )

    user_id, username, password_hash = result

    try:
        password_hasher.verify(
            password_hash, user.password
        )
    except VerifyMismatchError:
        raise HTTPException(
            status_code=401,
            detail="아이디 또는 비밀번호가 일치하지 않습니다."
        )

    now = datetime.now(timezone.utc)

    token = jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(
                minutes=TOKEN_EXPIRE_MINUTES
            )
        },
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return {
        "message": "로그인 성공",
        "access_token": token,
        "token_type": "bearer"
    }


# 로그인 회원 정보 조회
@app.get("/me")
def get_me(credentials=Depends(security)):

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="인증 토큰이 필요합니다."
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp"]}
        )

        user_id = int(payload["sub"])

    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="유효하지 않거나 만료된 토큰입니다."
        )

    with closing(sqlite3.connect(DB_PATH)) as conn:
        user = conn.execute(
            """
            SELECT id, username, created_at
            FROM users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="존재하지 않는 회원입니다."
        )

    return {
        "user_id": user[0],
        "username": user[1],
        "created_at": user[2]
    }


# 정렬왕 게임 화면
@app.get("/game", include_in_schema=False)
def game():
    return FileResponse(
        Path(__file__).resolve().parent
        / "sortking_account.html",
        media_type="text/html"
    )


from fastapi import Path as ApiPath


# 스테이지 진행 기록 테이블 생성
def init_progress_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                stage INTEGER NOT NULL
                    CHECK(stage BETWEEN 1 AND 60),
                cleared_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, stage),
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

        conn.commit()

    print("스테이지 기록 테이블 생성 완료")


init_progress_db()


# 스테이지 클리어 기록 저장
@app.put("/progress/{stage}")
def save_progress(
    stage: int = ApiPath(..., ge=1, le=60),
    current_user=Depends(get_me)
):
    user_id = current_user["user_id"]

    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")

        conn.execute("""
            INSERT INTO progress (user_id, stage)
            VALUES (?, ?)
            ON CONFLICT(user_id, stage) DO NOTHING
        """, (user_id, stage))

        conn.commit()

    return {
        "message": "클리어 기록 저장 완료",
        "stage": stage,
        "cleared": True
    }


# 내 스테이지 기록 조회
@app.get("/progress")
def get_progress(current_user=Depends(get_me)):

    user_id = current_user["user_id"]

    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute("""
            SELECT stage
            FROM progress
            WHERE user_id = ?
            ORDER BY stage
        """, (user_id,)).fetchall()

    cleared_stages = [row[0] for row in rows]

    return {
        "user_id": user_id,
        "cleared_stages": cleared_stages,
        "total_cleared": len(cleared_stages)
    }


# 랭킹 테이블 생성
with closing(sqlite3.connect(DB_PATH)) as conn:
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS records (
            user_id INTEGER NOT NULL,
            stage INTEGER NOT NULL
                CHECK(stage BETWEEN 1 AND 60),
            score INTEGER NOT NULL CHECK(score >= 0),
            moves INTEGER NOT NULL CHECK(moves >= 0),
            elapsed INTEGER NOT NULL CHECK(elapsed >= 0),
            recorded_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, stage),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    conn.commit()


class RecordRequest(BaseModel):
    stage: int = Field(ge=1, le=60, strict=True)
    score: int = Field(ge=0, le=1000000, strict=True)
    moves: int = Field(ge=0, le=1000000, strict=True)
    elapsed: int = Field(ge=0, le=86400, strict=True)


# 플레이 기록 저장
@app.post("/records")
def save_record(
    record: RecordRequest,
    current_user=Depends(get_me)
):
    user_id = current_user["user_id"]

    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")

        cursor = conn.execute("""
            INSERT INTO records
                (user_id, stage, score, moves, elapsed)
            VALUES (?, ?, ?, ?, ?)

            ON CONFLICT(user_id, stage) DO UPDATE SET
                score = excluded.score,
                moves = excluded.moves,
                elapsed = excluded.elapsed,
                recorded_at = CURRENT_TIMESTAMP

            WHERE excluded.score > records.score
               OR (excluded.score = records.score
                   AND excluded.elapsed < records.elapsed)
               OR (excluded.score = records.score
                   AND excluded.elapsed = records.elapsed
                   AND excluded.moves < records.moves)
        """, (user_id, record.stage, record.score,
              record.moves, record.elapsed))

        updated = cursor.rowcount > 0

        conn.execute("""
            INSERT INTO progress (user_id, stage)
            VALUES (?, ?)
            ON CONFLICT(user_id, stage) DO NOTHING
        """, (user_id, record.stage))

        conn.commit()

    return {
        "stage": record.stage,
        "record_updated": updated
    }


# 스테이지별 랭킹 조회
@app.get("/ranking/{stage}")
def get_ranking(
    stage: int = ApiPath(..., ge=1, le=60)
):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute("""
            SELECT u.username, r.score,
                   r.moves, r.elapsed
            FROM records r
            JOIN users u ON u.id = r.user_id
            WHERE r.stage = ?
            ORDER BY r.score DESC,
                     r.elapsed ASC,
                     r.moves ASC,
                     r.user_id ASC
            LIMIT 100
        """, (stage,)).fetchall()

    return {
        "stage": stage,
        "ranking": [
            {
                "rank": i,
                "username": row[0],
                "score": row[1],
                "moves": row[2],
                "elapsed": row[3]
            }
            for i, row in enumerate(rows, start=1)
        ]
    }
