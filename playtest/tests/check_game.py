"""Run the supplied game in a disposable checkout and a real browser, on loopback only."""

import argparse
import csv
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from io import StringIO
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sk_insights.selfcheck import account_checks

SOLVE = """() => {
 const g=window.__sortking, initial=g.getState();
 const route=g.generate(initial.n,initial.seed).path;
 for (const m of route) {
    if (m.add) {
       if (g.doAdd(1)!==1) throw Error('add');
    } else {
       if (!g.getState().b[m.a].at(-1).up) g.doFlip(m.a);
       if (!g.doMove(m.a,m.z,m.k)) throw Error('move');
    }
 }
 return g.getState().finished;
}"""


def wait_for(fn, seconds=10):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if fn():
            return
        time.sleep(0.05)
    raise TimeoutError("No expected result from the local test server")


def prepare(directory, source):
    project = directory / "sortking-backend"
    project.mkdir()
    for f in ["main.py", "database.py", "sortking_account.html"]:
        shutil.copyfile(source / f, project / f)
    # This file must never be opened by the launched application.
    (project / "sortking.db").write_bytes(b"Unchanged-original-DB-sentinel")
    return project


def accounts(api, game_db, password):
    assert api.get("/health").json()["status"] == "ok"
    assert api.get("/docs").status_code == 200
    schemas = api.get("/openapi.json").json()["components"]["schemas"]
    for model, n in [("RegisterRequest", 6), ("LoginRequest", 4)]:
        assert schemas[model]["properties"]["username"]["minLength"] == n
    account_checks(
        lambda path, body: api.post(path, json=body).status_code, game_db, password
    )


def play_controls(tab):
    """Exercise the actual server UI before enabling analytics."""

    def slot(i):
        return tab.locator(f'[data-dest="{i}"]')

    def travel(a, z):
        def center(node):
            box = node.bounding_box()
            assert box
            return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

        tab.mouse.move(*center(slot(a).locator(".tile.top")))
        tab.mouse.down()
        tab.mouse.move(*center(slot(z)), steps=7)
        assert tab.locator(".sk-hand").count() == 1
        tab.mouse.up()
        assert tab.locator(".sk-hand").count() == 0

    for n, a in enumerate([1, 1, 0, 0, 0], 10):
        travel(a, n)
    expect(tab.locator("#free")).to_have_text("0 / 5")
    first = slot(0).locator(".tile.top")
    expect(first).to_have_text("?")
    first.click()
    expect(first).to_have_text("🍎")
    expect(tab.locator("#free")).to_have_text("0 / 5")
    tab.click("#undo")
    expect(first).to_have_text("?")
    first.click()
    travel(14, 0)
    expect(tab.locator("#free")).to_have_text("1 / 5")
    expect(tab.locator("#moves")).to_have_text("6")
    assert tab.locator("#buffer .tile,#board .tile").count() == 45
    print("PASS server game drag to full tray, flip, undo, flip and drag back")


def run_browser(p, browser_path, base, api, key, password, folder, evidence=None):
    browser = p.chromium.launch(executable_path=browser_path, headless=True)
    ctx = browser.new_context(viewport={"width": 1366, "height": 910}, locale="ko-KR")
    game, report = ctx.new_page(), ctx.new_page()
    errors = []
    for tab in [game, report]:
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.set_default_timeout(8000)
    print("Browser", browser.version)
    headers = {"X-Analytics-Key": key}

    def totals():
        result = api.get("/analytics/summary", headers=headers)
        result.raise_for_status()
        return result.json()["totals"]

    report.goto(base + "/analytics/dashboard")
    assert key not in report.content()
    assert api.get("/analytics/summary").status_code == 403
    report.fill("#key", "wrong-key")
    report.click("#gate [type=submit]")
    expect(report.locator("#error")).to_be_visible()
    report.fill("#key", key)
    report.click("#gate [type=submit]")
    expect(report.locator("#empty")).to_be_visible()
    assert not report.evaluate(
        "k=>[location.href, JSON.stringify(localStorage),JSON.stringify(sessionStorage)].some(s=>s.includes(k))",
        key,
    )
    # Independent context. Its measurements are deleted before the next scenario.
    check = browser.new_context(viewport={"width": 1280, "height": 1000})
    tab = check.new_page()
    tab.set_default_timeout(8000)
    tab.on("pageerror", lambda e: errors.append(str(e)))
    tab.goto(base + "/game")
    ready = tab.locator("#sk-measure")
    expect(ready).to_be_enabled()
    src = (folder / "sortking-backend" / "sortking_account.html").read_text(
        encoding="utf-8-sig"
    )
    old = src[src.index("function rng(") : src.index("const KEY=")]
    checks = (ROOT / "tests" / "rule_checks.js").read_text(encoding="utf-8")
    matched = tab.evaluate(checks, {"before": old})
    assert len(matched) == 60
    if evidence:
        evidence.mkdir(parents=True, exist_ok=False)
        with (evidence / "replay_60.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as output:
            writer = csv.writer(output)
            writer.writerow(
                [
                    "스테이지",
                    "기존 묶음별 완성 줄",
                    "개선 묶음별 완성 줄",
                    "기존 자동 클리어",
                    "개선 자동 클리어",
                    "개선 풀이 경로의 보관 횟수",
                ]
            )
            for r in matched:
                writer.writerow(
                    [
                        r["stage"],
                        " → ".join(map(str, r["before"])),
                        " → ".join(map(str, r["after"])),
                        int(r["oldWin"]),
                        int(r["newWin"]),
                        r["buffer"],
                    ]
                )
        tab.screenshot(path=evidence / "01_stage_start.png", full_page=True)
    print(
        "PASS prepared +10 replay 60/60 -> 0/60 automatic wins, 600 extra seed paths, 6,000 card accounting checks"
    )
    assert tab.locator(".empty-card.reserved").count() == 10
    assert tab.locator(".empty-card:not(.reserved)").count() == 5
    assert not tab.evaluate("window.__sortking.doMove(0,1,1)")
    assert not tab.evaluate("window.__sortking.doMove(0,10,2)")
    tab.click("#add10")
    expect(tab.locator("#reserve")).to_have_text("대기 카드 5장")
    tab.click("#undo")
    assert tab.locator(".empty-card.reserved").count() == 10
    assert tab.evaluate("__sortking.getState().used") == 0
    tab.on("dialog", lambda dialog: dialog.accept())
    tab.click("#restart")
    play_controls(tab)
    assert totals()["attempts"] == 0
    tab.click("#restart")
    tab.check("#sk-measure")
    expect(ready).to_be_enabled()
    expect(tab.locator("#sk-measure-status")).to_contain_text("참여 중")
    tab.evaluate("""() => {
      const g=__sortking, s=g.getState(),route=g.generate(s.n,s.seed).path;
      for(const m of route){
        if(m.add)break;
        if(!g.getState().b[m.a].at(-1).up)g.doFlip(m.a);
        if(!g.doMove(m.a,m.z,m.k))throw Error('bad step');
      }
    }""")
    tab.click("#add10")
    expect(tab.locator("#complete")).to_have_text("4 / 10")
    tab.reload()
    expect(ready).to_be_enabled()
    tab.click("#add10")
    expect(tab.locator("#complete")).to_have_text("8 / 10")
    if evidence:
        tab.screenshot(path=evidence / "02_after_batch.png", full_page=True)
    expect(tab.locator("#add10")).to_be_disabled()
    expect(tab.locator("#add1")).to_be_disabled()
    tab.click("#hint")
    expect(tab.locator("#msg")).to_contain_text("보관함")

    def hit(column):
        selector = f'[data-dest="{column}"]'
        top = tab.locator(selector + " .tile.top")
        if top.count():
            top.click()
        else:
            tab.click(selector)

    hit(0)
    hit(10)
    expect(tab.locator("#free")).to_have_text("4 / 5")
    if evidence:
        tab.screenshot(path=evidence / "03_buffer.png", full_page=True)
    hit(5)
    hit(0)
    hit(10)
    hit(5)
    expect(tab.locator("#modalTitle")).to_have_text("정렬 완료!")
    expect(tab.locator("#complete")).to_have_text("10 / 10")
    wait_for(lambda: totals()["clears"] == 1)
    t = totals()
    assert (
        t["attempts"]
        == t["buffer_attempts"]
        == t["buffer_moves"]
        == t["batch_attempts"]
        == 1
    )
    assert t["batch_presses"] == 2 and t["batch_clears"] == 0
    report.click("#refresh")
    expect(report.locator("#batch-presses")).to_contain_text("2회")
    expect(report.locator("#buffer-attempts")).to_contain_text("1 / 1건")
    expect(report.locator("#batch-clears")).to_contain_text("0 / 1건")
    with report.expect_download() as wait:
        report.click("#csv")
    csv_data = list(
        csv.reader(StringIO(Path(wait.value.path()).read_text(encoding="utf-8-sig")))
    )
    assert csv_data[1][-5:] == ["1", "1", "0", "1", "2"]
    if evidence:
        assert key not in report.locator("body").inner_text()
        report.screenshot(path=evidence / "04_metrics.png", full_page=True)
    print(
        "PASS actual +10 twice, refresh, restore, hint, three manual moves, dashboard and CSV"
    )
    tab.click("#modalClose")
    tab.uncheck("#sk-measure")
    wait_for(lambda: totals()["attempts"] == 0)
    check.close()
    report.click("#refresh")
    expect(report.locator("#empty")).to_be_visible()

    game.goto(base + "/game")
    game.on("dialog", lambda dialog: dialog.accept())
    toggle = game.locator("#sk-measure")
    expect(toggle).to_be_enabled()
    assert not toggle.is_checked()
    assert not any(c["name"] == "sk_measure_v3" for c in ctx.cookies())
    game.click("#add1")
    game.click("#restart")
    assert totals()["attempts"] == 0
    game.check("#sk-measure")
    expect(toggle).to_be_enabled()
    expect(toggle).to_be_checked()
    expect(game.locator("#sk-measure-status")).to_contain_text("참여 중")
    assert totals()["attempts"] == 0
    print("PASS private dashboard, empty report, no consent, no attempts on page load")

    game.click("#add1")
    wait_for(lambda: totals()["attempts"] == 1)
    assert totals()["unfinished"] == 1
    game.reload()
    expect(toggle).to_be_enabled()
    expect(toggle).to_be_checked()
    game.click("#add1")
    game.click("#restart")
    wait_for(lambda: totals()["restarts"] == 1)
    assert totals()["attempts"] == 1
    report.click("#refresh")
    expect(report.locator("#total")).to_have_text("1")
    expect(report.locator("#rows tr td").nth(5)).to_have_text("1")
    game.click("#add1")
    game.click("[data-mode=daily]")
    wait_for(lambda: totals()["switches"] == 1)
    game.click("#add1")
    game.click("[data-mode=endless]")
    game.click("#add1")
    game.click("[data-mode=stage]")
    assert totals()["attempts"] == 2
    print("PASS add, reload, idempotent restart, switch, daily and endless excluded")
    assert game.evaluate("""() => Array.from({length:60},(_,i)=>
         __sortking.verify(i+1,14029+(i+1)*7919)).every(n=>n>0)""")
    print("PASS valid solution routes for 60 generated stage seeds")

    for name in ["qa04", "qa005"]:
        game.fill("#sk-username", name)
        game.fill("#sk-password", password)
        game.click("button[value=login]")
        expect(game.locator("#sk-member")).to_contain_text(name)
        game.click("#sk-logout")
    assert totals()["attempts"] == 2
    print("PASS old 4/5-character accounts sign in through the game form")
    game.fill("#sk-username", "qa005")
    game.fill("#sk-password", password)
    game.click("button[value=register]")
    expect(game.locator("#sk-auth-status")).to_contain_text("6~20")
    game.fill("#sk-username", "player")
    game.fill("#sk-password", password)
    game.click("button[value=register]")
    expect(game.locator("#sk-auth-status")).to_contain_text("HTTP 201")
    game.fill("#sk-password", password)
    game.click("button[value=login]")
    expect(game.locator("#sk-member")).to_contain_text("player")
    assert game.evaluate(SOLVE)
    expect(game.locator("#sk-progress-status")).to_contain_text("저장 완료")
    wait_for(lambda: totals()["clears"] == 1)
    token = api.post(
        "/login", json={"username": "player", "password": password}
    ).json()["access_token"]
    auth = {"Authorization": "Bearer " + token}
    assert api.get("/me", headers=auth).json()["username"] == "player"
    assert api.get("/progress", headers=auth).json()["cleared_stages"] == [1]
    assert api.get("/ranking/1").json()["ranking"][0]["username"] == "player"
    assert totals()["clear_rate"] == 33.3
    assert totals()["buffer_attempts"] == 1 and totals()["batch_attempts"] == 0
    assert totals()["attempts"] == 3
    print(
        "PASS UI credentials, stage 1 solved by game actions, records, progress, ranking, 1/3 = 33.3%"
    )

    report.click('button[data-days="14"]')
    expect(report.locator("#total")).to_have_text("3")
    expect(report.locator("#metrics")).to_contain_text("33.3%")
    with report.expect_download() as wait:
        report.click("#csv")
    csv_text = Path(wait.value.path()).read_text(encoding="utf-8-sig")
    rows = list(csv.reader(StringIO(csv_text)))
    assert rows[1][0] == "서버 기록" and rows[1][5:11] == [
        "3",
        "1",
        "33.3",
        "1",
        "1",
        "0",
    ]
    assert key not in csv_text and "player" not in csv_text
    report.click("#lock")
    expect(report.locator("#gate")).to_be_visible()
    report.click("#demoBtn")
    expect(report.locator("#note")).to_be_visible()
    report.click('button[data-days="30"]')
    report.select_option("#sort", "clear_rate")
    report.click("#next")
    expect(report.locator("#rows tr")).to_have_count(4)
    report.click("#before")
    with report.expect_download() as wait:
        report.click("#csv")
    assert "SAMPLE" in wait.value.suggested_filename
    assert "예시 데이터" in Path(wait.value.path()).read_text(encoding="utf-8-sig")
    for width in [1440, 1024, 768, 390, 360]:
        report.set_viewport_size({"width": width, "height": 900})
        assert report.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert totals()["attempts"] == 3
    print("PASS report, CSV, lock, separate sample, 5 desktop/mobile viewport widths")

    game.click("#modalClose")
    game.click("#next")
    game.click("#add1")
    wait_for(lambda: totals()["attempts"] == 4)
    game.select_option("#stage", "1")
    wait_for(lambda: totals()["switches"] == 2)
    game.click("#add1")
    wait_for(lambda: totals()["attempts"] == 5)
    assert totals()["unfinished"] == 1
    game.uncheck("#sk-measure")
    expect(toggle).to_be_enabled()
    wait_for(lambda: totals()["attempts"] == 0)
    assert api.get("/progress", headers=auth).json()["cleared_stages"] == [1]
    print("PASS stage selector and withdrawal deletes analytics only")

    def offline(route):
        route.abort()

    game.route("**/analytics/attempts*", offline)
    game.check("#sk-measure")
    expect(toggle).to_be_enabled()
    game.click("#add1")
    expect(game.locator("#sk-measure-status")).to_contain_text("대기")
    assert game.evaluate("__sortking.getState().used") == 2
    assert totals()["attempts"] == 0
    game.unroute("**/analytics/attempts*", offline)
    game.evaluate("window.dispatchEvent(new Event('online'))")
    wait_for(lambda: totals()["attempts"] == 1)
    game.close()
    assert totals()["unfinished"] == 1 and totals()["switches"] == 0
    print(
        "PASS network interruption, gameplay continues, retry, closed tab remains unfinished"
    )
    assert not errors, errors
    ctx.close()
    browser.close()


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--project", required=True, type=Path)
    args.add_argument("--zip", type=Path, default=ROOT)
    args.add_argument("--browser", help="Optional Chromium executable path")
    args.add_argument(
        "--evidence-dir",
        type=Path,
        help="Optional NEW folder for synthetic test results",
    )
    config = args.parse_args()
    with tempfile.TemporaryDirectory(prefix="sk-test-") as tmp:
        folder = Path(tmp)
        project = prepare(folder, config.project)
        before = {f.name: f.read_bytes() for f in project.iterdir()}
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = "http://127.0.0.1:" + str(port)
        state = folder / "state"
        log = folder / "startup.log"
        with log.open("wb") as output:
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-X",
                    "utf8",
                    str(config.zip.resolve()),
                    "--port",
                    str(port),
                    "--data-dir",
                    str(state),
                ],
                cwd=project,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
        try:
            with httpx.Client(base_url=base, timeout=40, trust_env=False) as api:

                def running():
                    if server.poll() is not None:
                        msg = log.read_text(encoding="utf-8", errors="replace")
                        raise AssertionError(
                            re.sub(r"ADMIN KEY\s+\S+", "[hidden]", msg)
                        )
                    try:
                        return api.get("/health").status_code == 200
                    except httpx.TransportError:
                        return False

                wait_for(running, 15)
                key = (
                    re.search(rb"ADMIN KEY\s+(\S+)", log.read_bytes())
                    .group(1)
                    .decode("ascii")
                )
                password = secrets.token_urlsafe(18)
                accounts(api, state / "playtest.db", password)
                with sync_playwright() as p:
                    run_browser(
                        p,
                        config.browser,
                        base,
                        api,
                        key,
                        password,
                        folder,
                        config.evidence_dir,
                    )
                assert {f.name: f.read_bytes() for f in project.iterdir()} == before
                print("PASS no checkout or DB changes")
        finally:
            server.terminate()
            try:
                server.wait(10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
