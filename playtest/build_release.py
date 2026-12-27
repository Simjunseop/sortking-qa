"""고친 배치 규칙과 드래그 판정을 배포용 게임 화면으로 만든다.

    python playtest/build_release.py

원본 sortking-backend/sortking_account.html은 비교용으로 그대로 둔다.
새 화면을 sortking_game.html로 만들고 main.py의 /game이 이 파일을 보여주게 한다.
여러 번 실행해도 결과는 같다.
"""

from pathlib import Path

from sk_insights.balance_patch import patch_game

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "sortking-backend"


def swap(text, old, new, count=1):
    if text.count(old) != count:
        raise SystemExit(f"중단: 바꿀 위치가 예상과 다릅니다 ({text.count(old)}곳) → {old[:50]}")
    return text.replace(old, new)


def build(html):
    html = patch_game(html)
    # 플레이테스트용 이름을 배포용으로 바꾼다.
    html = swap(html, "v3.3 · 조작 수정판 0.3.2", "v3.3")
    html = swap(html, "뒤집어! 정렬왕 · 보관함 플레이테스트</title>", "뒤집어! 정렬왕 v3.3</title>")
    html = html.replace("sortking-v33-playtest", "sortking-v33")
    # 가입은 6자부터, 로그인은 4자부터라는 것을 화면에서도 알려준다.
    html = swap(html, "영문·숫자·밑줄 4~20자", "영문·숫자·밑줄 6~20자")
    html = swap(
        html,
        "    setBusy(true);message('요청 처리 중...');",
        """    const minimum=mode==='register'?6:4;
    if(!/^[a-zA-Z0-9_]+$/.test(user.value)||user.value.length<minimum){
      message((mode==='register'?'회원가입':'로그인')+' 아이디는 영문·숫자·밑줄 '+minimum+'~20자로 입력해 주세요.',true);
      user.focus();return;
    }
    setBusy(true);message('요청 처리 중...');""",
    )
    return html


def edit(path, changes):
    with open(path, encoding="utf-8", newline="") as file:
        text = file.read()
    for old, new in changes:
        if new not in text:
            text = swap(text, old, new)
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(text)


def main():
    html = build((BACKEND / "sortking_account.html").read_text(encoding="utf-8-sig"))
    with open(BACKEND / "sortking_game.html", "w", encoding="utf-8", newline="\n") as file:
        file.write(html)
    edit(BACKEND / "main.py", [('/ "sortking_account.html"', '/ "sortking_game.html"')])
    edit(
        ROOT / "README.md",
        [
            (
                "- 이 기능은 로컬에서 확인했으며 Render에 배포된 게임에는 적용하지 않았습니다.",
                "- 배치 규칙과 드래그 수정은 배포된 게임(v3.3)에 적용했습니다. 플레이 기록 분석은 로컬에서만 확인했습니다.",
            )
        ],
    )
    print("완료: sortking_game.html 생성, main.py와 README.md 수정")


if __name__ == "__main__":
    main()
