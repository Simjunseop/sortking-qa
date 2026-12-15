
import xml.etree.ElementTree as ET

from datetime import datetime
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


tree = ET.parse("test_results/results.xml")
cases = tree.findall(".//testcase")

wb = Workbook()
ws = wb.active
ws.title = "테스트 결과"

ws.append([
    "번호", "테스트 항목", "결과",
    "실행 시간(초)", "실패 원인"
])

counts = {
    "PASS": 0,
    "FAIL": 0,
    "SKIP": 0,
    "ERROR": 0
}

for i, case in enumerate(cases, 1):
    result = "PASS"
    reason = ""

    for tag, status in [
        ("failure", "FAIL"),
        ("error", "ERROR"),
        ("skipped", "SKIP")
    ]:
        node = case.find(tag)

        if node is not None:
            result = status
            reason = node.get("message", "")
            break

    counts[result] += 1

    ws.append([
        i,
        case.get("name"),
        result,
        float(case.get("time", 0)),
        reason
    ])

    cell = ws.cell(ws.max_row, 3)

    colors = {
        "PASS": "D1E7DD",
        "FAIL": "F8D7DA",
        "ERROR": "F8D7DA",
        "SKIP": "FFF3CD"
    }

    cell.fill = PatternFill(
        "solid", fgColor=colors[result]
    )

    cell.alignment = Alignment(horizontal="center")

# 헤더 디자인
for cell in ws[1]:
    cell.fill = PatternFill(
        "solid", fgColor="245B4A"
    )
    cell.font = Font(
        color="FFFFFF", bold=True
    )

ws.column_dimensions["A"].width = 10
ws.column_dimensions["B"].width = 55
ws.column_dimensions["C"].width = 15
ws.column_dimensions["D"].width = 20
ws.column_dimensions["E"].width = 70

ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions

# 결과 요약 시트
summary = wb.create_sheet("결과 요약", 0)

summary.append(["항목", "결과"])
summary.append(["전체 TC", len(cases)])

for status, count in counts.items():
    summary.append([status, count])

summary.append([
    "PASS 비율",
    counts["PASS"] / len(cases) if cases else 0
])

summary["B7"].number_format = "0.00%"

summary.column_dimensions["A"].width = 25
summary.column_dimensions["B"].width = 20

for cell in summary[1]:
    cell.fill = PatternFill(
        "solid", fgColor="245B4A"
    )
    cell.font = Font(color="FFFFFF", bold=True)

timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)

path = Path(
    f"test_results/QA_Report_{timestamp}.xlsx"
)

# SORTKING_FAULT_DISPLAY_V1
def fault_verdicts(cases):
    """A passing injected TC proves the expected mutation was detected."""
    mapping = {
        "test_fault_injection[normal-60]": ("정상 대조군", 60, False),
        "test_fault_injection[card_loss-59]": ("카드 유실", 59, True),
        "test_fault_injection[card_duplicate-61]": ("카드 복제", 61, True),
    }
    rows = []
    for case in cases:
        name = case.get("name", "")
        if name not in mapping:
            continue
        label, expected_observed, injected = mapping[name]
        status = "PASS"
        for tag, value in (("error", "ERROR"), ("failure", "FAIL"), ("skipped", "SKIP")):
            if case.find(tag) is not None:
                status = value
                break
        # Do not infer actual game state when verification itself failed.
        confirmed = status == "PASS"
        verdict = ("FAIL" if injected else "PASS") if confirmed else "미확정"
        detection = ("검출 성공" if confirmed else "검출 미확정") if injected else ("정상 확인" if confirmed else "정상 미확정")
        rows.append((name, label, 60, expected_observed if confirmed else None,
                     verdict, detection, status, injected))
    return rows


fault_rows = fault_verdicts(cases)
if fault_rows:
    detail = wb.create_sheet("결함 주입 판정")
    detail.append(["테스트 항목", "정상 기대 수량", "실제 수량", "게임 판정", "자동화 검증", "pytest 결과"])
    for _, label, expected, actual, verdict, detection, status, _ in fault_rows:
        detail.append([label, expected, actual if actual is not None else "미확정", verdict, detection, status])
        cell = detail.cell(detail.max_row, 4)
        cell.fill = PatternFill("solid", fgColor={"PASS": "D1E7DD", "FAIL": "F8D7DA", "미확정": "FFF3CD"}[verdict])
        cell.font = Font(bold=True, color="9C0006" if verdict == "FAIL" else "245B4A")
        cell.alignment = Alignment(horizontal="center")
    for cell in detail[1]:
        cell.fill = PatternFill("solid", fgColor="245B4A")
        cell.font = Font(color="FFFFFF", bold=True)
    for col, width in zip("ABCDEF", (25, 20, 16, 18, 25, 18)):
        detail.column_dimensions[col].width = width
    detail.freeze_panes = "A2"
    detail.auto_filter.ref = detail.dimensions
    detail.append([])
    detail.append(["※ 의도적으로 주입한 게임 결함의 판정이며 실제 서비스 신규 결함이 아님"])
    detail.append(["※ pytest PASS는 기대한 결함 검출에 성공했다는 의미"])
    gp = sum(r[4] == "PASS" for r in fault_rows)
    gf = sum(r[4] == "FAIL" for r in fault_rows)
    gu = sum(r[4] == "미확정" for r in fault_rows)
    injected = sum(r[7] for r in fault_rows)
    detected = sum(r[7] and r[4] == "FAIL" for r in fault_rows)
    summary.append([])
    summary.append(["게임 판정 (결함 주입)", "의도된 결함 포함"])
    summary.append(["게임 PASS", gp])
    summary.append(["게임 FAIL (의도된 결함)", gf])
    summary.cell(summary.max_row, 2).fill = PatternFill("solid", fgColor="F8D7DA")
    summary.append(["게임 판정 미확정", gu])
    summary.append(["자동화 결함 검출", f"{detected}/{injected}건"])
    summary.column_dimensions["A"].width = max(30, summary.column_dimensions["A"].width or 0)

wb.save(path)

print(f"엑셀 보고서 생성 완료: {path}")
