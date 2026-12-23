"""Optional source deployment. This entry point uses the real game DB."""

import os
from pathlib import Path

from .integration import build_app

analytics_db = os.environ["ANALYTICS_DB"]
admin_key = os.environ["ANALYTICS_ADMIN_KEY"]
if not Path(analytics_db).is_absolute():
    raise ValueError("ANALYTICS_DB에는 절대 경로를 입력하세요.")

import main

app = build_app(
    main.app,
    Path(main.__file__).with_name("sortking_account.html"),
    analytics_db,
    admin_key,
    game_db=main.DB_PATH,
)
