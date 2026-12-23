"""그림 중심으로 조준했을 때 카드가 보이는 자리에 놓이는지 검사한다.

기존 테스트는 마우스 포인터를 칸 가운데에 맞췄다. 사람은 끌고 있는 카드 그림을 보고 놓는다.
이 테스트는 화면에 그려진 카드 그림의 중심을 재서 그 중심을 칸 가운데로 옮긴 뒤 놓는다.

    python tests/check_drop_point.py                 # 수정판 검사
    python tests/check_drop_point.py --html old.html # 다른 버전 검사
"""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = (
    ("PC 1366x768", dict(viewport={"width": 1366, "height": 768})),
    ("PC 1920x1080", dict(viewport={"width": 1920, "height": 1080})),
    (
        "PC 1366x768, 배율 150%",
        dict(viewport={"width": 1366, "height": 768}, device_scale_factor=1.5),
    ),
    (
        "터치 390x844",
        dict(
            viewport={"width": 390, "height": 844},
            device_scale_factor=3,
            is_mobile=True,
            has_touch=True,
        ),
    ),
)
ROUNDS = 10  # 화면 설정마다 왕복 10회, 모두 40회


def center(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


class Hand:
    """마우스와 터치를 같은 방식으로 다룬다."""

    def __init__(self, page, touch):
        self.page = page
        self.cdp = page.context.new_cdp_session(page) if touch else None

    def touch(self, kind, *point):
        points = [{"x": point[0], "y": point[1], "id": 1}] if point else []
        self.cdp.send(
            "Input.dispatchTouchEvent", {"type": "touch" + kind, "touchPoints": points}
        )

    def down(self, x, y):
        if self.cdp:
            return self.touch("Start", x, y)
        self.page.mouse.move(x, y)
        self.page.mouse.down()

    def move(self, x, y):
        self.touch("Move", x, y) if self.cdp else self.page.mouse.move(x, y, steps=4)

    def up(self):
        self.touch("End") if self.cdp else self.page.mouse.up()


def drop_by_picture(page, hand, source, target):
    """카드 그림의 중심을 target의 중심에 맞춰 놓고, 놓기 직전 상태를 돌려준다."""
    # 화면 끝에서는 자동 스크롤이 시작된다. 카드를 가운데에 두고 칸의 위치를 잰다.
    source.evaluate("node => node.scrollIntoView({ block: 'center' })")
    x, y = center(source)
    goal = center(target)
    assert 40 < goal[1] < page.viewport_size["height"] - 40, "카드와 칸이 한 화면에 없음"
    hand.down(x, y)
    hand.move(x + 12, y + 12)
    picture = center(page.locator(".sk-hand span").first)
    offset = (picture[0] - x - 12, picture[1] - y - 12)
    hand.move(goal[0] - offset[0], goal[1] - offset[1])
    lit = page.locator(".sk-hover").count() == 1
    hand.up()
    return lit, offset


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, default=ROOT / "SortKing_Playtest.html")
    parser.add_argument("--browser")
    config = parser.parse_args()
    passed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=config.browser)
        for name, options in SETTINGS:
            context = browser.new_context(locale="ko-KR", offline=True, **options)
            page = context.new_page()
            page.goto(config.html.resolve().as_uri())
            board = page.locator("#trial")
            if not board.count():
                board = page.locator("body")
            hand = Hand(page, options.get("has_touch", False))
            lane = lambda n: board.locator(f'[data-dest="{n}"]')
            count = lambda n: lane(n).locator(".tile").count()
            start, success = count(0), 0
            offset = (0, 0)
            for i in range(ROUNDS):
                slot = 10 + i % 5
                card = lane(0).locator('[data-order="1"]')
                lit, offset = drop_by_picture(page, hand, card, lane(slot))
                if not (lit and count(slot) == 1 and count(0) == start - 1):
                    continue
                lit, _ = drop_by_picture(
                    page, hand, lane(slot).locator(".tile"), lane(0).locator(".tile").first
                )
                success += lit and count(slot) == 0 and count(0) == start
            passed += success
            print(
                f"{'PASS' if success == ROUNDS else 'FAIL'} {name}  왕복 {success}/{ROUNDS}"
                f"  그림 중심과 포인터 차이 x {offset[0]:.2f}, y {offset[1]:.2f}px"
            )
            context.close()
        browser.close()
    total = len(SETTINGS) * ROUNDS
    print(f"합계 {passed}/{total}")
    raise SystemExit(passed != total)


if __name__ == "__main__":
    main()
