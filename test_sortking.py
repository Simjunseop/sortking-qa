
from playwright.sync_api import sync_playwright, expect


def test_game_start():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # 게임 페이지 접속
        page.goto("https://simjunseop.github.io/sortking/")

        # 게임 타이틀 검증
        expect(page).to_have_title("뒤집어! 정렬왕 v3.2")

        print("PASS: 게임 정상 접속")

        page.wait_for_timeout(3000)
        browser.close()

import pytest

@pytest.mark.parametrize("amount", [1, 10])
def test_add_cards(amount):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://simjunseop.github.io/sortking/")

        # 보드 위 카드 인식
        cards = page.locator("#board .tile")

        # 초기 카드 수량 검증
        expect(cards).to_have_count(45)
        expect(page.locator("#reserve")).to_have_text("대기 카드 15장")

        before = cards.count()

        # 카드 추가 버튼 클릭
        page.locator(f"#add{amount}").click()

        # 기대 결과와 실제 결과 비교
        expected = before + amount
        expect(cards).to_have_count(expected)

        # 대기 카드 수량 검증
        expect(page.locator("#reserve")).to_have_text(
            f"대기 카드 {15 - amount}장"
        )

        after = cards.count()

        print(f"\n[카드 {amount}장 추가 테스트]")
        print(f"추가 전: {before}장")
        print(f"기대 결과: {expected}장")
        print(f"실제 결과: {after}장")
        print("PASS: 카드 수량 정상")

        page.wait_for_timeout(2000)
        browser.close()

@pytest.mark.parametrize("remaining, amount", [
    (11, 10),
    (10, 10),
    (9, 10),
    (1, 10),
    (1, 1)
])
def test_add_cards_boundary(remaining, amount):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://simjunseop.github.io/sortking/")

        cards = page.locator("#board .tile")
        reserve = page.locator("#reserve")

        # 사전 조건 설정
        # 대기 카드를 원하는 수량만큼 남김
        for _ in range(15 - remaining):
            page.locator("#add1").click()

        expect(reserve).to_have_text(
            f"대기 카드 {remaining}장"
        )

        before = cards.count()

        # 카드 추가 버튼 클릭
        page.locator(f"#add{amount}").click()

        # 기대 결과 계산
        expected_add = min(remaining, amount)
        expected_total = before + expected_add

        # 실제 결과 검증
        expect(cards).to_have_count(expected_total)
        expect(reserve).to_have_text(
            f"대기 카드 {remaining - expected_add}장"
        )

        print(f"\n대기 카드: {remaining}장")
        print(f"조작: +{amount}장")
        print(f"기대 추가 수량: {expected_add}장")
        print(f"실제 추가 수량: {cards.count() - before}장")
        print("PASS: 경계값 검증 정상")

        browser.close()


def test_add_cards_empty():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://simjunseop.github.io/sortking/")

        # 모든 대기 카드 추가
        page.locator("#add10").click()
        page.locator("#add10").click()

        # 대기 카드 및 전체 카드 수량 확인
        expect(page.locator("#reserve")).to_have_text(
            "대기 카드 0장"
        )
        expect(page.locator("#board .tile")).to_have_count(60)

        # 버튼 비활성화 검증
        expect(page.locator("#add1")).to_be_disabled()
        expect(page.locator("#add10")).to_be_disabled()

        print("\nPASS: 대기 카드 소진 시 버튼 비활성화 정상")

        browser.close()


# 게임 내부 데이터 조회
def get_state(page):
    return page.evaluate("window.__sortking.getState()")


# 카드 종류 및 배치 정보 조회
def get_layout(page):
    state = get_state(page)
    return [[card["t"] for card in col] for col in state["b"]]


# 이동 가능한 출발 열과 도착 열 찾기
def find_columns(page, amount=1):
    board = get_state(page)["b"]

    for a in range(10):
        if len(board[a]) < amount:
            continue

        if not all(c["up"] for c in board[a][-amount:]):
            continue

        for z in range(10):
            if a != z and len(board[z]) + amount <= 6:
                return a, z

    raise AssertionError("이동 가능한 열을 찾지 못함")


# 실제 마우스 드래그 동작
def drag_card(page, a, z, amount=1, empty_space=False):
    source = page.locator(
        f'[data-dest="{a}"] .tile[data-order="{amount}"]'
    )

    if z is None:
        target = page.locator("h1")
    else:
        target = page.locator(f'[data-dest="{z}"]')

        if empty_space:
            target = target.locator(".empty-card").first

    source.scroll_into_view_if_needed()
    target.scroll_into_view_if_needed()

    start = source.bounding_box()
    end = target.bounding_box()

    assert start is not None
    assert end is not None

    page.mouse.move(
        start["x"] + start["width"] / 2,
        start["y"] + start["height"] / 2
    )

    page.mouse.down()

    page.mouse.move(
        end["x"] + end["width"] / 2,
        end["y"] + end["height"] / 2,
        steps=2
    )

    page.mouse.up()


# 이동 전후 데이터 비교
def verify_move(page, a, z, amount=1, empty_space=False):
    expected = get_layout(page)
    before_moves = get_state(page)["moves"]

    # 기대 결과를 미리 계산
    moving = expected[a][-amount:]
    expected[a] = expected[a][:-amount]
    expected[z].extend(moving)

    # 실제 카드 이동
    drag_card(page, a, z, amount, empty_space)

    # 기대 결과와 실제 데이터 비교
    assert get_layout(page) == expected

    # 화면에 표시된 카드 수량도 검증
    for i, col in enumerate(expected):
        expect(
            page.locator(f'[data-dest="{i}"] .tile')
        ).to_have_count(len(col))

    expect(page.locator("#moves")).to_have_text(
        str(before_moves + 1)
    )

    print(f"\nPASS: {a + 1}번 위치 → {z + 1}번 위치")
    print(f"이동 카드: {amount}장")


@pytest.fixture
def game_page():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": 1280, "height": 900}
        )
        page.goto("https://simjunseop.github.io/sortking/")
        expect(page.locator("#board .tile")).to_have_count(45)

        yield page

        browser.close()


# TC-010: 카드 1장 이동
def test_drag_single(game_page):
    a, z = find_columns(game_page)
    verify_move(game_page, a, z)


# TC-011: 빈 공간에 카드 2장 동시 이동
def test_drag_multiple(game_page):
    a, z = find_columns(game_page, amount=2)
    verify_move(game_page, a, z, 2, empty_space=True)


# TC-012: 게임 영역 외부에 드롭
def test_invalid_drop(game_page):
    before = get_state(game_page)
    a, _ = find_columns(game_page)

    drag_card(game_page, a, None)

    after = get_state(game_page)

    assert before["b"] == after["b"]
    assert before["moves"] == after["moves"]

    print("\nPASS: 잘못된 위치에 드롭 시 기존 상태 유지")


# TC-013: 반복 이동 후 카드 수량 검증
def test_card_conservation(game_page):
    from collections import Counter

    before = Counter(
        card for col in get_layout(game_page) for card in col
    )

    for _ in range(5):
        a, z = find_columns(game_page)
        verify_move(game_page, a, z)

    after = Counter(
        card for col in get_layout(game_page) for card in col
    )

    assert before == after

    print("\nPASS: 반복 이동 후 카드 유실 및 복제 없음")


# TC-014: 임시 보관함으로 이동
def test_move_to_buffer(game_page):
    a, _ = find_columns(game_page)

    verify_move(game_page, a, 10)

    expect(game_page.locator("#board .tile")).to_have_count(44)
    expect(game_page.locator("#buffer .tile")).to_have_count(1)
    expect(game_page.locator("#free")).to_have_text("4 / 5")

    print("\nPASS: 임시 보관함 이동 정상")


# TC-015: 임시 보관함에서 보드로 복귀
def test_move_from_buffer(game_page):
    a, _ = find_columns(game_page)

    verify_move(game_page, a, 10)
    verify_move(game_page, 10, a)

    expect(game_page.locator("#board .tile")).to_have_count(45)
    expect(game_page.locator("#buffer .tile")).to_have_count(0)
    expect(game_page.locator("#free")).to_have_text("5 / 5")

    print("\nPASS: 임시 보관함에서 보드 복귀 정상")


# 게임 상태 비교에 필요한 데이터 추출
def get_snapshot(page):
    state = get_state(page)

    return {
        "board": state["b"],
        "moves": state["moves"],
        "flips": state["flips"],
        "used": state["used"]
    }


# TC-016: 카드 이동 후 되돌리기
def test_undo_move(game_page):
    page = game_page

    before = get_snapshot(page)

    expect(page.locator("#undo")).to_be_disabled()

    a, z = find_columns(page)
    verify_move(page, a, z)

    expect(page.locator("#undo")).to_be_enabled()

    page.locator("#undo").click()

    assert get_snapshot(page) == before
    assert get_state(page)["undos"] == 1

    expect(page.locator("#moves")).to_have_text("0")
    expect(page.locator("#undo")).to_be_disabled()

    print("\nPASS: 카드 이동 전 상태 정상 복구")


# TC-017, 018: 카드 추가 후 되돌리기
@pytest.mark.parametrize("amount", [1, 10])
def test_undo_add(game_page, amount):
    page = game_page

    before = get_snapshot(page)

    page.locator(f"#add{amount}").click()

    expect(page.locator("#board .tile")).to_have_count(
        45 + amount
    )

    page.locator("#undo").click()

    assert get_snapshot(page) == before
    assert get_state(page)["undos"] == 1

    expect(page.locator("#board .tile")).to_have_count(45)
    expect(page.locator("#reserve")).to_have_text(
        "대기 카드 15장"
    )

    print(f"\nPASS: 추가 카드 {amount}장 정상 복구")


# TC-019, 020: 재시작 확인 및 취소
@pytest.mark.parametrize("accept", [True, False])
def test_restart(game_page, accept):
    page = game_page

    initial = get_snapshot(page)

    # 게임 상태 변경
    page.locator("#add1").click()

    a, z = find_columns(page)
    verify_move(page, a, z)

    page.locator("#hint").click()

    changed = get_snapshot(page)
    before = get_state(page)

    # 재시작 확인 팝업 처리
    if accept:
        page.once("dialog", lambda d: d.accept())
    else:
        page.once("dialog", lambda d: d.dismiss())

    page.locator("#restart").click()

    if accept:
        assert get_snapshot(page) == initial

        state = get_state(page)

        assert state["seed"] == before["seed"]
        assert state["n"] == before["n"]
        assert state["hints"] == 0
        assert state["undos"] == 0
        assert state["history"] == []

        expect(page.locator("#moves")).to_have_text("0")
        expect(page.locator("#reserve")).to_have_text(
            "대기 카드 15장"
        )
        expect(page.locator("#undo")).to_be_disabled()

        print("\nPASS: 재시작 시 초기 상태 정상 복구")

    else:
        assert get_snapshot(page) == changed

        state = get_state(page)

        assert state["history"] == before["history"]
        assert state["hints"] == before["hints"]
        assert state["undos"] == before["undos"]

        print("\nPASS: 재시작 취소 시 기존 상태 유지")


import random
import json

from pathlib import Path
from collections import Counter

import os

RANDOM_SEED = int(os.getenv("QA_SEED", "2026"))
TEST_COUNT = int(os.getenv("QA_COUNT", "100"))


# 게임 상태 정상 여부 검증
def check_invariants(page):
    state = get_state(page)
    board = state["b"]

    board_count = sum(len(col) for col in board[:10])
    buffer_count = sum(len(col) for col in board[10:])
    remaining = 15 - state["used"]

    # 전체 카드 수량 검증
    assert board_count + buffer_count + remaining == 60

    # 최대 수용량 검증
    assert all(len(col) <= 6 for col in board[:10])
    assert all(len(col) <= 1 for col in board[10:])

    assert 0 <= state["used"] <= 15

    # 화면과 내부 데이터 비교
    expect(page.locator("#board .tile")).to_have_count(
        board_count
    )
    expect(page.locator("#buffer .tile")).to_have_count(
        buffer_count
    )
    expect(page.locator("#reserve")).to_have_text(
        f"대기 카드 {remaining}장"
    )
    expect(page.locator("#moves")).to_have_text(
        str(state["moves"])
    )
    expect(page.locator("#free")).to_have_text(
        f"{5 - buffer_count} / 5"
    )


# 현재 가능한 모든 조작 수집
def get_random_actions(page):
    state = get_state(page)
    board = state["b"]
    actions = []

    for a, col in enumerate(board):
        if not col:
            continue

        # 숨은 카드 공개
        if not col[-1]["up"]:
            actions.append(("flip", a))
            continue

        # 이동 가능한 카드 조합 탐색
        for k in range(1, len(col) + 1):
            if not all(c["up"] for c in col[-k:]):
                break

            for z in range(15):
                capacity = 6 if z < 10 else 1

                if a != z and len(board[z]) + k <= capacity:
                    actions.append(("move", a, z, k))

    # 카드 추가 가능 여부
    if page.locator("#add1").is_enabled():
        actions.append(("add", 1))
        actions.append(("add", 10))

    # 되돌리기 가능 여부
    if page.locator("#undo").is_enabled():
        actions.append(("undo",))

    return actions


# TC-021: 무작위 반복 테스트
from qa_pause import checkpoint, finish_random


def test_random_play(game_page):
    page = game_page
    rng = random.Random(RANDOM_SEED)

    logs = []
    from datetime import datetime

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    result_dir = Path("test_results") / f"seed_{RANDOM_SEED}_{timestamp}"
    result_dir.mkdir(parents=True, exist_ok=True)

    try:
        check_invariants(page)

        checkpoint(0, TEST_COUNT)
        for i in range(TEST_COUNT):
            before = get_state(page)

            if before["finished"]:
                break

            actions = get_random_actions(page)

            assert actions, "실행 가능한 조작 없음"

            action = rng.choice(actions)
            kind = action[0]

            logs.append({
                "step": i + 1,
                "action": action
            })

            print(f"\n[{i + 1}/{TEST_COUNT}] {action}")

            before_cards = Counter(
                c["t"] for col in before["b"] for c in col
            )

            if kind == "move":
                _, a, z, k = action
                verify_move(page, a, z, k)

            elif kind == "flip":
                _, a = action

                # 드래그 직후 클릭 제한 시간 고려
                page.wait_for_timeout(400)

                page.locator(
                    f'[data-dest="{a}"] .tile[data-order="1"]'
                ).click()

                after = get_state(page)

                assert after["b"][a][-1]["up"]
                assert after["flips"] == before["flips"] + 1

            elif kind == "add":
                _, amount = action

                free = sum(
                    6 - len(col) for col in before["b"][:10]
                )

                expected = min(
                    amount, 15 - before["used"], free
                )

                page.locator(f"#add{amount}").click()

                assert get_state(page)["used"] == (
                    before["used"] + expected
                )

            elif kind == "undo":
                expected = before["history"][-1]

                page.locator("#undo").click()

                after = get_state(page)

                for key in ["b", "moves", "flips", "used"]:
                    assert after[key] == expected[key]

            # 카드 이동 및 공개 과정에서
            # 카드 종류와 수량이 유지되는지 검증
            if kind in ["move", "flip"]:
                after_cards = Counter(
                    c["t"]
                    for col in get_state(page)["b"]
                    for c in col
                )

                assert before_cards == after_cards

            check_invariants(page)

            logs[-1]["result"] = "PASS"
            checkpoint(i + 1, TEST_COUNT)

        print(f"\nPASS: 무작위 조작 {len(logs)}회 완료")

    except Exception as e:
        if logs:
            logs[-1]["result"] = "FAIL"
            logs[-1]["error"] = str(e)

        page.screenshot(
            path=str(result_dir / "failure.png"),
            full_page=True
        )

        print("\nFAIL: 비정상 동작 검출")
        print(f"Seed: {RANDOM_SEED}")
        print(f"실패 단계: {len(logs)}")

        raise

    finally:
        finish_random()
        report = {
            "seed": RANDOM_SEED,
            "total": len(logs),
            "pass": sum(
                log.get("result") == "PASS" for log in logs
            ),
            "fail": sum(
                log.get("result") == "FAIL" for log in logs
            ),
            "logs": logs
        }

        with open(
            result_dir / "random_test_log.json",
            "w",
            encoding="utf-8"
        ) as f:
            json.dump(
                report, f, ensure_ascii=False, indent=2
            )

# 결함 주입 테스트
@pytest.mark.parametrize("fault, expected_total", [
    ("normal", 60),
    ("card_loss", 59),
    ("card_duplicate", 61)
])
def test_fault_injection(game_page, fault, expected_total):
    from datetime import datetime

    page = game_page

    original = "b[z].push(...b[a].splice(-k));return true"

    mutations = {
        "normal": original,
        "card_loss": "b[a].splice(-k);return true",
        "card_duplicate": (
            "b[z].push(...b[a].slice(-k));return true"
        )
    }

    applied = []

    # 브라우저에서만 게임 소스코드 변경
    def inject_fault(route):
        response = route.fetch()
        html = response.text()

        if html.count(original) != 1:
            route.fulfill(response=response)
            return

        modified = html.replace(
            original, mutations[fault], 1
        )

        applied.append(True)

        route.fulfill(
            response=response,
            body=modified
        )

    page.route(
        "https://simjunseop.github.io/sortking/",
        inject_fault
    )

    page.reload()

    assert applied, "결함 주입 실패: 소스코드 확인 필요"

    # 조작 전 정상 상태 확인
    check_invariants(page)

    before = get_state(page)
    a, z = find_columns(page)

    # 카드 1장 이동
    drag_card(page, a, z)

    after = get_state(page)

    # 전체 카드 수량 계산
    actual_total = (
        sum(len(col) for col in after["b"])
        + 15 - after["used"]
    )

    # 의도한 결함이 발생했는지 확인
    assert actual_total == expected_total

    print(f"\n테스트 유형: {fault}")
    print(f"출발 위치: {a + 1}")
    print(f"도착 위치: {z + 1}")
    print("정상 기대 수량: 60장")
    print(f"실제 수량: {actual_total}장")

    if fault == "normal":
        check_invariants(page)
        print("PASS: 정상 동작 검증")
        return

    # 기존 자동화 툴이 결함을 검출하는지 확인
    with pytest.raises(AssertionError):
        check_invariants(page)

    print("DETECTED: 카드 수량 불일치 검출")

    # 결함 증빙 저장
    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    result_dir = (
        Path("test_results")
        / "fault_injection"
        / f"{fault}_{timestamp}"
    )

    result_dir.mkdir(parents=True, exist_ok=True)

    page.screenshot(
        path=str(result_dir / "failure.png"),
        full_page=True
    )

    report = {
        "test_type": "fault_injection",
        "fault": fault,
        "expected": 60,
        "actual": actual_total,
        "detected": True,
        "source_column": a + 1,
        "target_column": z + 1,
        "before": before,
        "after": after
    }

    with open(
        result_dir / "defect_report.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            report, f,
            ensure_ascii=False,
            indent=2
        )

    print(f"증빙 저장: {result_dir}")
    print("PASS: 자동화 툴의 결함 검출 성공")

@pytest.mark.parametrize("stage, capacity, initial, reserve", [
    (1, 6, 45, 15),
    (10, 6, 45, 15),
    (11, 7, 52, 18),
    (20, 7, 52, 18),
    (21, 8, 60, 20),
    (30, 8, 60, 20),
    (31, 9, 67, 23),
    (40, 9, 67, 23),
    (41, 10, 80, 20),
    (50, 10, 80, 20),
    (51, 10, 80, 20),
    (60, 10, 80, 20)
])
def test_stage_boundary(
    game_page, stage, capacity, initial, reserve
):
    page = game_page

    page.add_init_script("""
        const saved = JSON.parse(
            localStorage.getItem("sortking-v32") || "{}"
        );
        saved.unlocked = 60;
        saved.records = saved.records || {};

        localStorage.setItem(
            "sortking-v32", JSON.stringify(saved)
        );
    """)

    page.reload()

    # 스테이지 잠금 해제 여부 확인
    option = page.locator(
        f'#stage option[value="{stage}"]'
    )

    expect(option).to_be_enabled(timeout=3000)

    # 스테이지 선택
    page.locator("#stage").select_option(
        str(stage), timeout=3000
    )

    page.reload()

    # 검증할 스테이지 선택
    page.locator("#stage").select_option(str(stage))

    state = get_state(page)
    cards = page.locator("#board .tile")

    # 스테이지 진입 및 초기 데이터 검증
    assert state["n"] == stage
    assert state["mode"] == "stage"
    assert state["moves"] == 0

    expect(cards).to_have_count(initial)

    expect(page.locator("#capacity")).to_have_text(
        f"줄당 {capacity}장"
    )

    expect(page.locator("#reserve")).to_have_text(
        f"대기 카드 {reserve}장"
    )

    assert all(
        len(col) <= capacity
        for col in state["b"][:10]
    )

    assert sum(
        len(col) for col in state["b"]
    ) + reserve == capacity * 10

    before = get_snapshot(page)

    # 카드 10장 추가 검증
    page.locator("#add10").click()

    expect(cards).to_have_count(initial + 10)

    expect(page.locator("#reserve")).to_have_text(
        f"대기 카드 {reserve - 10}장"
    )

    after = get_state(page)

    assert all(
        len(col) <= capacity
        for col in after["b"][:10]
    )

    # 카드 추가 후 되돌리기 검증
    page.locator("#undo").click()

    assert get_snapshot(page) == before

    expect(cards).to_have_count(initial)

    expect(page.locator("#reserve")).to_have_text(
        f"대기 카드 {reserve}장"
    )

    print(f"\n[STAGE {stage:02d}]")
    print(f"전체 카드: {capacity * 10}장")
    print(f"열당 최대 수용량: {capacity}장")
    print(f"초기 배치: {initial}장")
    print(f"대기 카드: {reserve}장")
    print("PASS: 초기 배치 및 카드 추가 정상")
    print("PASS: 되돌리기 정상")


@pytest.mark.parametrize("stage", range(1, 61))
def test_stage_clear(game_page, stage):
    page = game_page

    # 실제 스테이지별 Seed
    seed = 14029 + stage * 7919

    # 난이도별 기대 수용량
    capacity = [6, 7, 8, 9, 10, 10][
        (stage - 1) // 10
    ]

    try:
        result = page.evaluate("""
            ({stage, seed}) => {
                const game = window.__sortking;

                // 정답 경로 조회
                const g = game.generate(stage, seed);

                // 스테이지 시작
                game.start("stage", stage, seed);

                let moves = 0;
                let flips = 0;
                let added = 0;

                for (const action of g.path) {

                    if (action.add) {
                        const count = game.doAdd(1);

                        if (count !== 1) {
                            throw Error("카드 추가 실패");
                        }

                        added++;

                    } else {
                        const state = game.getState();
                        const card =
                            state.b[action.a].at(-1);

                        if (!card.up) {
                            game.doFlip(action.a);
                            flips++;

                            if (!game.getState()
                                .b[action.a].at(-1).up) {
                                throw Error("카드 공개 실패");
                            }
                        }

                        const success = game.doMove(
                            action.a,
                            action.z,
                            action.k
                        );

                        if (!success) {
                            throw Error("카드 이동 실패");
                        }

                        moves++;
                    }
                }

                return {
                    state: game.getState(),
                    moves,
                    flips,
                    added,
                    reserveTotal: g.queue.length
                };
            }
        """, {"stage": stage, "seed": seed})

        state = result["state"]
        board = state["b"]

        # 클리어 상태 검증
        assert state["finished"] is True
        assert state["n"] == stage
        assert state["seed"] == seed

        # 모든 열의 카드 종류와 수량 검증
        for col in board[:10]:
            assert len(col) == capacity
            assert len(set(c["t"] for c in col)) == 1
            assert all(c["up"] for c in col)

        # 종류별 전체 카드 수량 검증
        counts = Counter(
            c["t"]
            for col in board
            for c in col
        )

        assert counts == Counter({
            t: capacity for t in range(10)
        })

        # 임시 보관함 및 대기 카드 검증
        assert all(not col for col in board[10:])
        assert state["used"] == result["reserveTotal"]

        # 실제 조작 횟수 검증
        assert state["moves"] == result["moves"]
        assert state["flips"] == result["flips"]

        # 화면 및 클리어 팝업 검증
        expect(page.locator("#complete")).to_have_text(
            "10 / 10"
        )

        expect(page.locator("#reserve")).to_have_text(
            "대기 카드 0장"
        )

        expect(page.locator("#modal")).to_be_visible()

        expect(page.locator("#modalTitle")).to_have_text(
            "정렬 완료!"
        )

        print(f"\\n[STAGE {stage:02d}]")
        print(f"Seed: {seed}")
        print(f"이동 횟수: {result['moves']}")
        print(f"뒤집기 횟수: {result['flips']}")
        print(f"추가 카드: {result['added']}장")
        print("PASS: 스테이지 클리어 가능")

    except Exception:
        result_dir = Path("test_results/stage_failure")
        result_dir.mkdir(parents=True, exist_ok=True)

        page.screenshot(
            path=str(result_dir / f"stage_{stage}.png"),
            full_page=True
        )

        print(f"FAIL: STAGE {stage}, Seed {seed}")

        raise
