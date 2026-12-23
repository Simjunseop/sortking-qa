"""Exercise the standalone comparison using the actual Chromium mouse, keyboard and touch paths.

No game functions are called to play or to mutate the board. The assertions read the DOM.
"""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def center(locator):
    box = locator.bounding_box()
    assert box, locator
    return (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


class Player:
    def __init__(self, tab, side="trial", touch=False):
        self.tab = tab
        self.side = side
        self.panel = tab.locator("#" + side)
        self.cdp = tab.context.new_cdp_session(tab) if touch else None

    def lane(self, n):
        return self.panel.locator(f'[data-dest="{n}"]')

    def at(self, n, rank=1):
        return self.lane(n).locator(f'[data-order="{rank}"]')

    def read(self, n):
        return self.lane(n).locator(".tile").all_text_contents()

    def layout(self):
        return self.panel.locator("[data-dest]").evaluate_all(
            """lanes=>lanes.map(lane=>Array.from(lane.querySelectorAll('.tile'),x=>x.textContent))"""
        )

    def press(self, l):
        if isinstance(l, str):
            l = self.tab.locator(l)
        if self.cdp:
            l.tap()
        else:
            l.click()

    def message(self):
        return self.panel.locator(".instruction").inner_text()

    def count(self, expected):
        board = self.layout()
        total = sum(map(len, board))
        assert (
            len(board) == 15
            and total == expected
            and all(len(b) < 2 for b in board[10:])
        ), (expected, board)

    def finished(self):
        return self.panel.get_attribute("data-finished") == "yes"

    def screenshot(self, folder, name, whole=False):
        if folder:
            self.tab.screenshot(
                path=folder / (name + ".png"), full_page=whole, animations="disabled"
            )

    def touch(self, kind, pt=None):
        self.cdp.send(
            "Input.dispatchTouchEvent",
            {
                "type": "touch" + kind,
                "touchPoints": []
                if pt is None
                else [{"x": pt[0], "y": pt[1], "id": 1}],
            },
        )

    def drag(self, source, target, photo=None, cancel=False):
        start = center(source)
        end = center(target)
        if self.cdp:
            self.touch("Start", start)
            for i in range(1, 7):
                self.touch("Move", [s + (e - s) * i / 6 for s, e in zip(start, end)])
        else:
            self.tab.mouse.move(*start)
            self.tab.mouse.down()
            self.tab.mouse.move(*end, steps=6)
        if photo:
            assert self.tab.locator(".sk-hand").count() == 1
            assert self.tab.locator(".sk-hover").count() == 1
            self.screenshot(*photo)
        if self.cdp:
            self.touch("Cancel" if cancel else "End")
        else:
            if cancel:
                self.tab.keyboard.press("Escape")
            self.tab.mouse.up()
        assert self.tab.locator(".sk-hand,.sk-held,.sk-dragging").count() == 0

    def drop(self, a, z, rank=1, **opts):
        self.drag(self.at(a, rank), self.lane(z), **opts)


def full_tray(p, folder=None):
    l = Player(p.tab, "old")
    p.press("#both")
    p.count(55)
    p.press("#both")
    assert l.finished() and not p.finished()
    assert p.read(0) == ["🐱", "🍎", "🍎", "🍎", "🍎", "?"]
    previous = l.layout()
    p.screenshot(folder, "00_comparison", True)
    p.press(p.at(0, 6))
    assert p.read(0)[-1] == "?" and "먼저" in p.message()
    for n in range(10, 15):
        p.drop(0, n)
        p.count(60)
    # Click immediately after the final release, without any previous click debounce.
    p.press(p.at(0))
    assert p.read(0) == ["🍎"], (p.layout(), p.message())
    assert p.layout()[10:] == [["🐱"], ["🍎"], ["🍎"], ["🍎"], ["🍎"]]
    p.press(p.panel.locator(".undo"))
    assert p.read(0) == ["?"] and p.panel.locator(".slot.has").count() == 5
    p.screenshot(folder, "06_exposed")
    p.press(p.at(0))
    assert p.read(0) == ["🍎"]
    p.screenshot(folder, "07_flipped")
    for i in range(11, 15):
        p.drop(i, 0, photo=(folder, "08_drag") if i == 11 and folder else None)
        p.count(60)
    p.drop(5, 0)
    p.drop(10, 5)
    p.count(60)
    assert p.finished() and p.read(0) == ["🍎"] * 6 and p.read(5) == ["🐱"] * 6
    assert "11회" in p.message() and "뒤집기 1회" in p.message()
    assert previous == l.layout()
    p.screenshot(folder, "09_clear")
    p.press(p.panel.locator(".undo"))
    assert not p.finished() and p.read(10) == ["🐱"]
    p.press(p.at(10))
    p.press(p.at(5))
    assert p.finished()
    p.press("#reset")
    print(
        "PASS full tray -> immediate flip + undo, reverse drag, column transfer, 10/10"
    )


def mixed_solution(p, folder):
    """Reproduce a visible, independently played path from the original shuffled layout."""
    p.press(p.panel.locator(".again"))
    p.screenshot(folder, "11_mixed")

    # Columns 1–10 and slots 11–15. No hint clicks or calls to the solution engine.
    def route(steps):
        for a, z in steps:
            target = p.lane(z - 1)
            p.drag(p.at(a - 1), target.locator(".num") if z <= 10 else target)

    route(
        [
            (3, 11),
            (10, 3),
            (5, 10),
            (4, 5),
            (7, 10),
            (9, 7),
            (8, 9),
            (2, 8),
            (2, 3),
            (6, 12),
            (2, 6),
        ]
    )
    assert p.read(1) == ["?", "?"]
    p.press(p.at(1))
    assert p.read(1) == ["🍋", "?"]
    p.screenshot(folder, "12_mixed_flip")
    route([(11, 2), (12, 2)])
    p.count(45)
    p.press(p.panel.locator(".ten"))
    p.press(p.panel.locator(".ten"))
    assert p.panel.locator(".column.mixed").count() == 2
    route([(1, 14), (6, 1), (14, 6)])
    p.count(60)
    assert p.finished() and p.panel.locator(".slot.has").count() == 0
    assert p.panel.locator(".tools small").inner_text() == "이동 16 · 뒤집기 1 · 힌트 0"
    assert "보관함 사용 3회" in p.message()
    p.screenshot(folder, "13_mixed_clear")
    print(
        "PASS mixed stage 1 from scratch, 16 moves, one flip, three deposits and zero hints"
    )


def manual_supply(p):
    """Selecting individual destinations also allows a solution with no buffer use."""
    by_face = {p.read(i)[0]: str(i) for i in range(10)}
    for _ in range(15):
        item = p.panel.locator(".preview b").inner_text()
        p.panel.locator(".target").select_option(by_face[item])
        p.press(p.panel.locator(".one"))
    p.count(60)
    assert p.finished() and "보관함 사용 0회" in p.message()
    p.press("#reset")
    print("PASS +1 with fifteen chosen target columns, zero buffer uses")


def exercise(browser, url, size, touch, errors, folder=None):
    ctx = browser.new_context(
        viewport={"width": size[0], "height": size[1]},
        locale="ko-KR",
        is_mobile=touch,
        has_touch=touch,
        offline=True,
    )
    tab = ctx.new_page()
    tab.set_default_timeout(3000)
    tab.on("pageerror", lambda e: errors.append(str(e)))
    tab.goto(url)
    print("Input", size, "touch" if touch else "mouse")
    p = Player(tab, touch=touch)
    p.count(45)
    assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth")
    full_tray(p, folder if not touch else None)
    # All of these moves happen BEFORE the first draw.
    before = p.layout()
    p.drop(0, 10, cancel=True)
    assert p.layout() == before
    p.drop(0, 10, rank=2)
    assert p.layout() == before and "한 장" in p.message()
    p.drag(p.at(0), p.lane(1).locator(".reserved"))
    assert p.layout() == before and "대기" in p.message()
    p.drag(p.at(0), p.lane(1).locator(".space"))
    assert len(p.read(1)) == len(before[1]) + 1
    p.press(p.panel.locator(".undo"))
    assert p.layout() == before
    for i in range(10, 13):
        p.press(p.at(0))
        p.press(p.lane(i))
    assert p.read(0) == ["?"]
    p.press(p.at(10))
    p.press(p.at(0))
    assert p.read(0) == ["🍎"] and p.read(10) == ["🍎"]
    if touch:
        p.screenshot(folder, "10_mobile")
    p.drop(10, 13)
    assert p.read(10) == [] and p.read(13) == ["🍎"]
    p.drop(13, 12)
    assert p.read(13) == ["🍎"] and p.read(12) == ["🍎"]
    p.drop(13, 0)
    assert p.read(0) == ["🍎", "🍎"]
    p.count(45)
    p.press("#reset")
    p.press("#both")
    p.press("#both")
    after = p.layout()
    # Two consecutive hidden cards at the bottom of the sixth lane.
    for i in range(10, 14):
        p.drop(5, i)
    assert p.read(5) == ["?", "?"]
    p.press(p.at(5, 2))
    assert p.read(5) == ["?", "?"]
    p.press(p.at(5))
    assert p.read(5) == ["🐱", "?"]
    p.drop(5, 14)
    p.press(p.at(5))
    assert p.read(5) == ["🐱"]
    p.count(60)
    p.press("#reset")
    p.press("#both")
    p.press("#both")
    p.drop(0, 10)
    p.drop(0, 11)
    source = p.read(5)
    dest = p.read(0)
    p.drop(5, 0, rank=2)
    assert p.read(0) == source[:2] + dest and p.read(5) == source[2:]
    p.count(60)
    p.press(p.panel.locator(".undo"))
    p.press(p.panel.locator(".undo"))
    p.press(p.panel.locator(".undo"))
    assert p.layout() == after
    p.drop(1, 14)
    assert p.read(14) == ["🍋"]
    p.drop(14, 1)
    assert p.layout() == after
    # Alternative valid solution, starting at column 6.
    for a, z in [(5, 12), (0, 5), (12, 0)]:
        p.press(p.at(a))
        p.press(p.lane(z) if z >= 10 else p.at(z))
    assert p.finished()
    p.press("#reset")
    p.press("#mixed")
    p.count(45)
    assert before != p.layout()
    initial = p.layout()
    p.drop(0, 12)
    assert p.read(12) == initial[0][:1]
    p.press(p.panel.locator(".again"))
    assert p.layout() == initial
    p.press(p.panel.locator(".hint"))
    assert p.panel.locator(".advice").count() > 0
    p.press(p.panel.locator(".one"))
    p.count(46)
    p.press(p.panel.locator(".undo"))
    assert p.layout() == initial
    mixed_solution(p, None if touch else folder)
    p.press("#prep")
    assert p.layout() == before
    if not touch:
        manual_supply(p)
        l = Player(tab, "old")
        left = l.layout()
        p.drag(p.at(0), l.lane(10))
        p.drag(p.at(0), tab.locator("h1"))
        assert l.layout() == left and p.layout() == before
        l.drop(0, 10)
        l.drop(0, 11)
        assert l.read(0)[0] == "?"
        l.press(l.at(0))
        assert l.read(0)[0] == "🍎" and p.layout() == before
        for n in range(10, 13):
            p.at(0).press("Enter")
            p.lane(n).locator(".spot").press("Space")
        assert p.read(0) == ["?"]
        p.at(0).press("Enter")
        assert p.read(0) == ["🍎"]
    print(
        "PASS first draw not required, covered and exposed ?, full buffer, invalid drops, cancel, stack order, reverse solution and reset"
    )
    ctx.close()


def all_stages(browser, url, errors):
    tab = browser.new_page(
        viewport={"width": 1366, "height": 810}, locale="ko-KR", offline=True
    )
    tab.on("pageerror", lambda e: errors.append(str(e)))
    tab.goto(url)
    p = Player(tab)
    original = Player(tab, "old")
    for n in range(1, 61):
        tab.select_option("#stages", str(n))
        cap = (6, 7, 8, 9, 10, 10)[(n - 1) // 10]
        assert p.panel.locator(".space").count() == 5
        assert not p.finished() and not original.finished()
        for _ in range(3):
            if tab.locator("#both").is_enabled():
                tab.click("#both")
        p.count(cap * 10)
        original.count(cap * 10)
        assert original.finished() and not p.finished(), n
        assert p.panel.locator(".column.mixed").count() == 2 * (
            1 if n == 1 else min(5, 2 + (n - 1) // 10)
        )
    print("PASS stage selector & paired batch button on all 60 pre-sorted boards")
    for w, h in (
        (320, 568),
        (360, 740),
        (390, 852),
        (414, 896),
        (590, 800),
        (591, 805),
        (740, 1100),
        (820, 1180),
        (1001, 700),
        (1024, 768),
        (1182, 800),
        (1366, 768),
        (1440, 900),
        (1920, 1080),
    ):
        tab.set_viewport_size({"width": w, "height": h})
        tab.select_option("#stages", "1")
        assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth"), w
        p.press("#both")
        p.press("#both")
        assert original.finished() and not p.finished()
        for a, z in ((0, 10), (5, 0), (10, 5)):
            p.press(p.at(a))
            p.press(p.at(z) if z < 10 else p.lane(z))
        assert p.finished()
    print("PASS stage 1 in 14 viewport sizes from 320 to 1920px")
    tab.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, default=ROOT / "SortKing_Playtest.html")
    parser.add_argument("--browser")
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--all-stages", action="store_true")
    config = parser.parse_args()
    if config.evidence_dir:
        config.evidence_dir.mkdir(parents=True, exist_ok=False)
    url = config.html.resolve().as_uri()
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=config.browser)
        print("Chromium", browser.version)
        for dims, mobile in [((1366, 800), False), ((390, 852), True)]:
            exercise(browser, url, dims, mobile, errors, config.evidence_dir)
        if config.all_stages:
            all_stages(browser, url, errors)
        assert not errors, errors
        print("PASS no script errors")
        browser.close()


if __name__ == "__main__":
    main()
