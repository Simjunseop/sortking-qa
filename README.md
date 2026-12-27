# SortKing QA Automation

정렬 퍼즐 게임을 대상으로 게임 로직부터 API 및 DB까지 검증 범위를 확장한 개인 QA 프로젝트입니다.

> **최근 작업** : 플레이 기록 분석, 카드 배치 규칙 개선, 드래그 판정 수정 → [14. 플레이 기록 분석과 배치 규칙 개선](#14-플레이-기록-분석과-배치-규칙-개선)

## 1. 프로젝트 목적

- 반복적인 수동 테스트의 자동화
- 정상 및 예외 상황에 대한 테스트 설계
- API 응답과 DB 데이터의 정합성 검증
- 통합 회귀 테스트 실패 원인 분석 및 개선

## 2. 사용 기술

| 구분 | 기술 |
|---|---|
| 게임 로직 테스트 | Python, pytest |
| 자동화 실행 | GUI Runner |
| 백엔드 | FastAPI |
| API 테스트 | Swagger, Postman |
| 인증 | JWT |
| 데이터베이스 | SQLite, SQL |
| 결과 보고서 | Excel |
| 구현 지원 | ChatGPT, Codex, Claude |

## 3. 테스트 결과

| 항목 | 결과 |
|---|---|
| 게임 로직 회귀 테스트 | 96/96 PASS |
| 게임 로직 전체 실행 시간 | 190.44초 |
| API 자동 검증 | 186/186 PASS |
| API 전체 실행 시간 | 5.551초 |
| API 평균 응답 시간 | 19ms |
| DB 무결성 위반 데이터 | 0건 |
| 랭킹 제한 | DB 101건 / API 100명 반환 |

API 검증 개수는 Postman assertion 기준입니다.
API 결과는 신규 가입 기준을 4자에서 6자로 변경하기 전에 측정했습니다.
측정 결과는 로컬 테스트 환경을 기준으로 합니다.

## 4. 테스트 생산성 비교

동일한 경계값 및 예외 테스트 6개를 비교했습니다.

| 구분 | 실행 시간 |
|---|---:|
| 수동 테스트 | 27.86초 |
| 자동 테스트 | 8.67초 |
| 절감 시간 | 19.19초 |
| 시간 단축률 | 68.88% |

1회 비교 측정 결과이며 테스트 코드 개발 시간은 제외했습니다.

## 5. 통합 회귀 테스트 개선

개별 API 테스트 통과 이후 전체 실행 과정에서
인증 정보 및 사용자 변수 참조 불일치가 발생했습니다.

| 실행 단계 | PASS | FAIL |
|---|---:|---:|
| 최초 실행 | 169 | 17 |
| 재실행 | 184 | 2 |
| 변수 저장 방식 개선 | 185 | 1 |
| 변수 참조 방식 개선 | 186 | 0 |

테스트 스크립트의 변수 저장 및 참조 방식을 개선하여
전체 검증 항목이 통과하는 것을 확인했습니다.

## 6. DB 검증 범위

- 중복 회원 데이터
- 중복 스테이지 클리어 기록
- 허용 범위를 벗어난 게임 기록
- 존재하지 않는 회원의 게임 기록
- 클리어 정보가 없는 게임 기록
- 랭킹 저장 데이터 및 조회 제한

검증 쿼리: [db_validation.sql](sql/db_validation.sql)

## 7. 테스트 증빙

[Excel 테스트 결과 보고서](evidence/QA_Report_20261210_210251.xlsx)

## 8. 게임 플레이

https://sortking-qa.onrender.com/game

최신 웹 게임은 FastAPI 백엔드와 연동하여 Render에 배포했습니다.

## 9. 프로젝트 기여 범위

테스트 요구사항 및 검증 기준 정의, 테스트 실행,
실패 결과 확인, 개선 방향 설정 및 재검증을 수행했습니다.

게임과 테스트 자동화 코드는 생성형 AI의 도움을 받아
구현한 개인 프로젝트입니다.

## 10. 실행 환경 안내

JWT 비밀키와 인증 토큰 및 로컬 DB는 공개하지 않습니다.

만료 토큰 검증과 랭킹 최대 인원 검증에는
별도의 테스트 데이터 준비가 필요합니다.

상세 실행 및 테스트 데이터 준비 절차는 추가 정리 예정입니다.

## 11. 실제 테스트 실행 화면

### Python 게임 로직 자동화

![pytest 96 PASS](evidence/pytest_96_pass.png)

### Postman 최초 통합 테스트

![Postman 17 FAIL](evidence/postman_initial_17_fail.png)

### Postman 최종 통합 테스트

![Postman 186 PASS](evidence/postman_final_186_pass.png)

## 12. 실행 방법 (Windows)

### 게임 로직 자동화

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe sortking_gui.py
```

### FastAPI 백엔드 실행

```powershell
cd sortking-backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SORTKING_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(32))")
.\.venv\Scripts\python.exe -m uvicorn main:app --port 8001
```

Swagger: http://127.0.0.1:8001/docs

### API 테스트

postman 폴더에 테스트 요청 및 검증 스크립트의
YAML 소스 파일을 보관합니다.

- Base URL: http://127.0.0.1:8001
- 회원가입 및 로그인 후 인증 토큰 발급
- 진행도, 게임 기록, 랭킹 API 검증
- 만료 토큰 및 랭킹 제한 테스트는 별도 Fixture 생성 필요

### SQL 검증

백엔드 실행 후 생성된 SQLite DB를 대상으로
sql/db_validation.sql의 쿼리를 실행합니다.

기존 측정 결과는 증빙 폴더에서 확인할 수 있습니다.
새로운 PC에서의 전체 테스트 재현은 아직 검증하지 않았습니다.


## 13. 클라우드 배포 및 Smoke Test

- 배포 환경: Render / FastAPI / SQLite
- 배포일: 2026-12-15
- 수동 Smoke Test: 10/10 PASS
- 회원가입, 로그인, 진행도 저장, 랭킹 반영 검증
- 게임 결과와 서버 저장 기록 일치 확인

게임 접속: https://sortking-qa.onrender.com/game
API 문서: https://sortking-qa.onrender.com/docs

무료 시연 서버이므로 첫 접속이 지연될 수 있으며
절전 및 재시작 시 DB가 초기화될 수 있습니다.
테스트용 계정만 사용해 주세요.

### 로그인 화면
![Login](evidence/deployment_login.png)

### 스테이지 클리어
![Clear](evidence/deployment_clear.png)

### 서버 랭킹
![Ranking](evidence/deployment_ranking.png)

## 14. 플레이 기록 분석과 배치 규칙 개선

직접 플레이하던 중 '+10장'을 두 번 누르자 남은 카드가 모두 제자리에 놓이며 게임이 끝났습니다.
마지막 조작이 '+10장'이었는지 기록하고 카드가 놓이는 규칙을 바꿔 비교했습니다.

기존 규칙은 힌트용 정답 경로의 줄, 같은 그림이 있는 줄, 빈 줄, 카드가 가장 적은 줄 순서로 카드를 놓았습니다.
아래는 60개 스테이지를 한 경로씩, 그림을 미리 맞춘 뒤 '+10장'만 눌러 재생한 결과입니다.

| 배치 규칙 | 자동 완료 | 첫 판에서 완성된 줄 |
|---|---:|---:|
| 기존 규칙 | 60/60 | 10줄 |
| 정답 경로 제외 | 40/60 | 10줄 |
| 같은 그림 우선 조건도 제외 | 0/60 | 1줄 |
| 개선 규칙 (줄 순서대로 배치) | 0/60 | 8줄 |

개선 규칙에서는 처음에 자유롭게 쓰는 빈칸을 5칸으로 줄였고 (첫 판 기준 15칸 → 5칸), 카드가 나오는 순서도 함께 바꿨습니다.
60개 스테이지 모두 끝까지 풀 수 있는 경로가 있는 것을 확인했습니다.

### 드래그 판정 수정

카드 그림을 보관함 가운데에 놓아도 카드가 제자리로 돌아오는 문제를 플레이 중 발견했습니다.
기존 테스트는 카드 그림이 아닌 마우스 포인터를 칸 가운데에 맞췄기 때문에 통과했습니다.
그림 중심을 기준으로 놓는 테스트를 추가하고 판정 위치를 수정했습니다.

| 비교 화면 왕복 이동 | 수정 전 | 수정 후 |
|---|---:|---:|
| PC 3개 화면 설정, 터치 1개 화면 설정 | 10/40 | 40/40 |

| 수정 전 | 수정 후 |
|---|---|
| ![수정 전](playtest/evidence/14_drop_before.png) | ![수정 후](playtest/evidence/15_drop_after.png) |

- 코드: [playtest](playtest) / 바로 해 보기: [SortKing_Playtest.html](playtest/SortKing_Playtest.html)을 내려받아 브라우저로 열기
- 상세 결과: [TEST_RESULTS.md](playtest/TEST_RESULTS.md)
- 배치 규칙과 드래그 수정은 배포된 게임(v3.3)에 적용했습니다. 플레이 기록 분석은 로컬에서만 확인했습니다.
- 외부 이용자 대상 테스트는 아직 진행하지 않았습니다.
