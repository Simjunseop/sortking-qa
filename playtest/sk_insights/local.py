"""Launch a local playtest with the user's own API and game, outside their checkout."""

import argparse
import importlib
import os
import secrets
import shutil
import socket
import sys
import tempfile
from pathlib import Path

from .integration import build_app, decorate


def locate(project=None):
    paths = [project] if project else [Path.cwd(), Path(sys.argv[0]).resolve().parent]
    for path in paths:
        for folder in (path, path / "sortking-backend"):
            if all(
                (folder / name).is_file()
                for name in ("main.py", "database.py", "sortking_account.html")
            ):
                return folder.resolve()
    raise ValueError(
        "main.py, database.py, sortking_account.html이 있는 sortking-backend 폴더에서 실행하세요."
    )


def prepare(folder, state, temp, secret):
    game_path = folder / "sortking_account.html"
    decorate(game_path.read_text(encoding="utf-8-sig"))
    state = state.resolve()
    if state == folder or folder in state.parents:
        raise ValueError("실습 데이터는 프로젝트 밖의 별도 폴더에 저장하세요.")
    state.mkdir(parents=True, exist_ok=True)
    game_db = state / "playtest.db"
    analytics_db = state / "attempts.db"
    original_db = folder / "sortking.db"
    for db in (game_db, analytics_db):
        if db.is_symlink() or (db.exists() and original_db.exists() and db.samefile(original_db)):
            raise ValueError("실습 DB 경로가 다른 파일을 가리킵니다. 별도 폴더를 지정하세요.")
    # This adapter expects the submitted two-module layout.
    for name in ("database.py", "main.py"):
        shutil.copyfile(folder / name, temp / name)
    if "database" in sys.modules or "main" in sys.modules:
        raise RuntimeError("새 파이썬 프로세스에서 실행하세요.")
    os.environ["SORTKING_JWT_SECRET"] = secrets.token_urlsafe(36)
    os.chdir(temp)
    sys.path.insert(0, str(temp))
    db = importlib.import_module("database")
    db.DB_PATH = game_db
    backend = importlib.import_module("main")
    if Path(backend.DB_PATH).resolve() != game_db:
        raise ValueError("원본 게임 DB를 분리할 수 없어 실행을 중단했습니다.")
    return build_app(backend.app, game_path, analytics_db, secret, game_db=game_db)


def run():
    parser = argparse.ArgumentParser(description="SortKing 분석 실습 서버")
    parser.add_argument("--check", action="store_true", help="일회용 DB에서 로컬 기능 확인 후 종료")
    parser.add_argument("--project", type=Path, help="sortking-backend 폴더")
    parser.add_argument("--port", type=int, default=8004)
    parser.add_argument("--data-dir", type=Path, default=Path.home() / ".sortking-playtest" / "v03")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("포트는 1024~65535 범위에서 선택하세요.")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    old_cwd = Path.cwd()
    host = "127.0.0.1"
    origin = f"http://{host}:{args.port}"
    try:
        import uvicorn

        with socket.socket() as check:
            try:
                check.bind((host, 0 if args.check else args.port))
            except OSError:
                parser.error(
                    f"{args.port} 포트를 사용할 수 없습니다. --port {args.port + 1 if args.port < 65535 else 8005} 옵션을 붙여 실행하세요."
                )
        folder = locate(args.project)
        key = secrets.token_urlsafe(30)
        with tempfile.TemporaryDirectory(prefix="sortking-app-") as tmp:
            try:
                temp = Path(tmp).resolve()
                state = temp / "check" if args.check else args.data_dir
                app = prepare(folder, state, temp, key)
                if args.check:
                    from .selfcheck import check_app

                    check_app(app, state, key)
                    return
                print("\n  SortKing v0.3.2  |  로컬 실습 전용")
                print(f"  게임         {origin}/game")
                print(f"  분석 화면    {origin}/analytics/dashboard")
                print(f"  ADMIN KEY    {key}")
                print("  관리자 키는 이 PC에서만 사용하세요. 종료하려면 Ctrl+C\n", flush=True)
                uvicorn.run(app, host=host, port=args.port, access_log=False, proxy_headers=False)
            finally:
                os.chdir(old_cwd)
    except ModuleNotFoundError as exc:
        parser.error(f"{exc.name} 모듈을 찾지 못했습니다. 백엔드의 .venv 파이썬인지 확인하세요.")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
