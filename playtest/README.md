# SortKing v0.3.2 · 카드 조작과 대기 규칙 비교

**바로 플레이하려면** `SortKing_Playtest.html`을 브라우저로 여세요. 상단에 **조작 수정판 · 0.3.2**이 표시됩니다. 두 보드는 각각 자유롭게 조작할 수 있습니다. PC에서는 오른쪽, 좁은 화면에서는 위쪽이 개선판입니다. 비교 모드는 새로고침하면 초기화되며 서버로 데이터를 전송하지 않습니다.

## 첫 스테이지 플레이

- **처음부터**를 누르면 섞인 카드 45장으로 시작합니다. **미리 정렬**을 누르면 대기 카드를 받기 직전 상태에서 시작합니다. 시작 방식이나 스테이지를 바꾸면 두 보드를 다시 시작합니다.
- 카드를 직접 끌어 놓거나 출발 카드와 목적지를 차례로 누르세요. 두 번째 카드를 잡으면 맨 위 카드까지 함께 움직입니다. 그림이 드러난 카드만 이동할 수 있습니다.
- **맨 위로 드러난 물음표**를 누르면 한 장이 뒤집힙니다. 임시 보관함이 가득 차 있어도 뒤집을 수 있습니다. 그 아래 물음표는 위에 있는 카드를 먼저 옮기세요.
- 임시 보관함은 한 칸에 한 장씩 보관합니다. 보관한 카드도 보드나 비어 있는 다른 보관 칸으로 끌 수 있습니다. **되돌리기**로 직전의 뒤집기, 이동, 대기 카드 받기를 취소합니다.
- **두 보드에 +10장**을 두 번 누르면 미리 정렬한 1스테이지에서 기존판은 10줄, 개선판은 8줄이 완성됩니다. 개선판에서 1열의 고양이를 보관함에, 6열의 사과를 1열에, 보관했던 고양이를 6열에 놓으면 완성됩니다. 보관함을 몇 번 써야 한다는 조건은 없습니다.

[조작 문제 재현과 수정 결과](TEST_RESULTS.md)에서 실제 조작 화면을 볼 수 있습니다.

## 계정과 플레이 분석을 함께 쓸 때

아래 설정은 로컬 서버용입니다. 서버는 원본 v3.2 게임에 v3.3 배치 규칙과 비교판의 입력 처리를 적용합니다. 기존 v0.3의 포트와 저장 위치를 사용합니다. 같은 포트에서 실행 중인 구버전은 먼저 종료하세요.

기존 v0.2 서버를 켠 상태로도 실행할 수 있습니다. ZIP을 풀지 않고 `sortking-backend`에 둔 상태에서 PowerShell을 사용하세요.

```powershell
Set-Location 'C:\Users\USER\Desktop\Sortking_QA\sortking-backend'
.\.venv\Scripts\python.exe -I .\SortKing_Playtest_v0.3.2.zip
```

- [정렬왕 게임 열기](http://127.0.0.1:8004/game)에서 게스트로 시작할 수 있습니다.
- [플레이 분석 열기](http://127.0.0.1:8004/analytics/dashboard)에 새 터미널의 `ADMIN KEY` 값을 입력합니다. 키는 재실행 때마다 바뀌며 공유하지 않습니다.
- 집계가 필요하면 게임에서 **플레이 분석에 참여할게요**를 선택하고 참여 중 표시가 뜬 뒤 플레이하세요. 선택 전에는 분석 시도를 수집하지 않습니다.
- 초록색 **빈칸**은 자유롭게 사용할 수 있고 사선이 있는 **대기** 칸은 대기 카드를 받으며 차례로 열립니다. +10장은 남은 카드가 10장보다 적으면 남은 수량만 넣습니다.
- +1장은 원하는 열로 직접 받을 수 있습니다. 힌트가 추천하는 경로에서는 순서대로 받습니다. 다른 배치로 진행 중이라면 완전한 해법을 안내하지 못할 수 있습니다.
- 게임 중 보이는 **보관**은 보드에서 보관함에 넣은 횟수입니다. 되돌려도 실제 사용 횟수는 유지합니다. 빈 보관함 수는 현재 상태 기준으로 복원합니다.

`--check`를 명령 끝에 붙이면 일회용 DB에서 서버·API·계정 호환성·집계 검사를 실행하고 종료합니다. 포트가 이미 사용 중이면 `--port 8005`를 덧붙여 출력된 주소로 접속하세요. 종료하려면 Ctrl+C를 사용합니다.

## 저장 분리

| 항목 | 기존 v0.2 | 이번 v0.3 |
|---|---|---|
| 기본 포트 | 8003 | 8004 |
| 폴더 | `%USERPROFILE%\.sortking-playtest\v02` | `%USERPROFILE%\.sortking-playtest\v03` |
| 분석 쿠키 | sk_measure_v2 | sk_measure_v3 |

실행 폴더의 `main.py`, `database.py`, `sortking_account.html`이 필요합니다. Python 파일은 임시 사본을 사용하고 HTML은 메모리에서만 연결합니다. 기존 `sortking.db`는 복사하지 않습니다. 새 계정과 진행 기록은 v03 아래 `playtest.db`, 분석 데이터는 `attempts.db`에 저장합니다. 버전별로 테스트 계정과 랭킹도 분리합니다. v0.2의 데이터를 v0.3으로 옮기거나 같은 폴더를 지정하지 마세요.

분석은 선택한 브라우저의 무작위 쿠키 해시와 시도 ID, 스테이지, 시각, 결과, 조작 통계를 사용합니다. 참여를 해제하고 확인하면 이 브라우저의 분석 기록을 삭제합니다. 참여 쿠키는 30일 후 만료되고 만료된 데이터는 서버 시작, 참여 등록 또는 집계 시 정리됩니다. 분석 철회는 게임 계정, 게임 기록, 내려받은 CSV에 영향을 주지 않습니다.

## 결과 확인

- 대시보드의 **카드 조작**은 종료된 시도가 기준입니다. 클리어·재시작·전환 결과가 도착해야 반영됩니다.
- 보관함에 넣은 횟수와 보관함을 한 번 이상 사용한 시도 수를 구분합니다. +10장도 동일합니다. 남은 5장을 +10장 버튼으로 받으면 일괄 추가 1회입니다.
- **+10장으로 끝난 클리어**는 최종 조작만 나타냅니다. 실제 플레이에서 미리 정렬한 뒤 다른 조작 없이 일괄 추가만 했다는 뜻까지 담지는 않습니다.
- [사례 정리](CASE_STUDY.md), [검증 결과](TEST_RESULTS.md), [60개 재현 로그](evidence/replay_60.csv), [읽기 전용 SQL](audit.sql)을 함께 제공합니다.

## 개발과 자동화 검사

실행에는 기존 백엔드의 FastAPI, Pydantic 2, Uvicorn, PyJWT, argon2-cffi를 사용합니다. 실행용 ZIP을 원본 프로젝트에 풀어 덮어쓰지 마세요. 아래 절차는 별도 임시 폴더에서 코드를 살펴보고 브라우저까지 재검사할 때만 필요합니다.

```powershell
$backend = (Get-Location).Path
$archive = Join-Path $backend 'SortKing_Playtest_v0.3.2.zip'
$review = Join-Path $env:TEMP ("SortKingReview_" + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $archive -DestinationPath $review
.\.venv\Scripts\python.exe -m venv "$review\.tools"
$py = "$review\.tools\Scripts\python.exe"
& $py -m pip install -r "$review\requirements-test.txt"
& $py -m playwright install chromium
Push-Location $review
& $py -m pytest -q tests\test_metrics.py
& $py tests\check_controls.py --all-stages --evidence-dir .\input_results
& $py tests\check_drop_point.py
& $py tests\check_game.py --project "$backend" --zip "$archive" --evidence-dir .\new_results
Pop-Location
```

`sk_insights/balance.js`에 배치와 풀이 규칙, `balance_ui.js`에 게임 안내, `card_input.js`에 비교 화면과 게임에서 사용하는 클릭·터치·드래그 처리, `balance_patch.py`에 v3.2 연결 코드가 있습니다. 원본 게임 구조가 달라지면 해당 연결 지점을 확인해야 합니다. 이 버전은 로컬 평가용입니다. 프로젝트 Git 변경, 배포, 운영 DB 전환은 자동으로 실행하지 않습니다.
