"""Attach measurement to the SortKing v3.2 page in memory. No frontend file writes."""

from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response

from .balance_patch import patch_game
from .service import make_router

ASSETS = files("sk_insights")
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}

NOTICE = """
<section id="sk-optin" aria-label="플레이 분석 설정">
  <div><label><input type="checkbox" id="sk-measure" disabled> 플레이 분석에 참여할게요 <small>선택</small></label>
    <span id="sk-measure-status" role="status"></span></div>
  <details><summary>수집 항목과 삭제 방법</summary>
    스테이지 모드의 첫 카드 조작부터 시도와 결과, 소요 시간, 이동·힌트·되돌리기·보관함·+10장 사용 횟수와 +10장으로 끝났는지를 기록합니다.
    분석용 브라우저 쿠키는 30일 후 만료되며 만료된 자료는 이후 서버 실행, 참여 등록 또는 집계 시 삭제합니다.
    계정 정보는 분석 DB에 저장하지 않습니다. 체크를 해제하고 삭제를 확인하면 이 브라우저의 분석 기록이 사라집니다.
    게임은 참여하지 않아도 이용할 수 있습니다.
  </details>
</section>
"""
HEAD = """
<style>
#sk-optin{background:#f4f8ef;border:1px solid #cbd9c8;border-radius:12px;margin:0 0 12px;
 padding:10px 14px;font-size:12px;line-height:1.65;color:#405e53;word-break:keep-all}
#sk-optin>div{display:flex;flex-wrap:wrap;align-items:center;gap:3px 14px}
#sk-optin label{display:flex;align-items:center;gap:6px;font-weight:700;color:#205741;cursor:pointer}
#sk-optin input{accent-color:#236c55;width:16px;height:16px;margin:0}
#sk-optin small{font-size:10px;border:1px solid #b4cbbd;padding:0 5px;border-radius:5px}
#sk-optin details{margin-top:4px;font-size:11px}
#sk-optin summary{cursor:pointer;width:fit-content}
#sk-measure-status[data-error="yes"]{color:#993526}
</style>
<script src="/analytics/tracker.js" defer></script>
"""


def decorate(html):
    """Fail explicitly on a changed game structure to avoid misleading empty charts."""

    html = patch_game(html)

    def swap(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise ValueError(
                "게임 화면의 구조가 예상과 다릅니다. 원본 파일을 유지하세요. 확인할 부분 → " + old[:48]
            )
        html = html.replace(old, new, 1)

    swap("</head>", HEAD + "</head>")
    swap('<nav class="modes"', NOTICE + '<nav class="modes"')
    # Dispatching events keeps the game independent of loading and network errors.
    swap("function commit(){", "function commit(){window.dispatchEvent(new Event('sk:action'));")
    for anchor, event in (
        ("start(S.mode,S.n,S.seed)", "restart"),
        ("start(m,m==='stage'?data.unlocked:m==='daily'?31:21)", "switch"),
    ):
        swap(anchor, "{window.dispatchEvent(new Event('sk:" + event + "'));" + anchor + "}")
    swap(
        "$('stage').onchange=e=>start('stage',+e.target.value);",
        "$('stage').onchange=e=>{window.dispatchEvent(new Event('sk:switch'));start('stage',+e.target.value)};",
    )
    if "new CustomEvent('sortking:stage-cleared'" not in html or "let G,S," not in html:
        raise ValueError("게임의 클리어 이벤트와 상태 변수를 확인하세요.")
    # Keep the legacy login policy while making the changed signup policy discoverable.
    html = html.replace("영문·숫자·밑줄 4~20자", "영문·숫자·밑줄")
    fields = '<fieldset id="sk-auth-fields">'
    if html.count(fields) == 1:
        swap(
            fields,
            '<p style="margin:0 0 8px">아이디는 가입 시 6~20자, 로그인 시 4~20자입니다.</p>' + fields,
        )
    anchor = "const credentials={username:user.value,password:password.value};"
    if html.count(anchor) == 1:
        swap(
            anchor,
            anchor
            + """
    const minimum=mode==='register'?6:4;
    if(!/^[a-zA-Z0-9_]+$/.test(user.value) || user.value.length<minimum || user.value.length>20){
      message((minimum===6?'회원가입':'로그인')+' 아이디는 영문, 숫자, 밑줄로 '+minimum+'~20자까지 입력해 주세요.',true);
      user.focus();return;
    }""",
        )
    return html


def build_app(original, game_file, analytics_db, admin_key, *, game_db):
    analytics_db, game_db = Path(analytics_db).resolve(), Path(game_db).resolve()
    if analytics_db == game_db or (
        analytics_db.exists() and game_db.exists() and analytics_db.samefile(game_db)
    ):
        raise ValueError("게임 DB와 분석 DB에는 서로 다른 파일을 지정하세요.")
    game = decorate(Path(game_file).read_text(encoding="utf-8-sig"))
    script = ASSETS.joinpath("tracker.js").read_text(encoding="utf-8")
    dashboard = ASSETS.joinpath("dashboard.html").read_text(encoding="utf-8")
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.include_router(make_router(analytics_db, admin_key))

    @app.middleware("http")
    async def no_cache(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/analytics/") or request.url.path == "/game":
            response.headers.update(HEADERS)
        return response

    @app.get("/game")
    def play():
        return HTMLResponse(game)

    @app.get("/analytics/dashboard")
    def overview():
        return HTMLResponse(dashboard)

    @app.get("/analytics/tracker.js")
    def script_file():
        return Response(script, media_type="application/javascript")

    # Keep the existing FastAPI routes, including the game's Swagger schema.
    app.mount("/", original)
    return app
