import os
import re
import shutil
import subprocess
import sys
import threading
import queue
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "test_results"
MODES = {
    "전체 테스트 (96 TC)": "",
    "기능 검증 (20 TC)": "not test_random_play and not test_fault_injection and not test_stage_boundary and not test_stage_clear",
    "무작위 반복 (1 TC)": "test_random_play",
    "결함 주입 (3 TC)": "test_fault_injection",
    "스테이지 경계값 (12 TC)": "test_stage_boundary",
    "스테이지 클리어 (60 TC)": "test_stage_clear",
}



def summarize(path):
    cases = ET.parse(path).findall(".//testcase")
    counts = {"PASS": 0, "FAIL": 0, "ERROR": 0, "SKIP": 0}
    for case in cases:
        status = "PASS"
        for tag, label in (("error", "ERROR"), ("failure", "FAIL"), ("skipped", "SKIP")):
            if case.find(tag) is not None:
                status = label
                break
        counts[status] += 1
    return len(cases), counts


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


class SortKingGUI:
    def __init__(self, root):
        self.root = root
        root.title("SORTKING QA Automation Tool")
        root.geometry("850x620")
        root.minsize(680, 500)
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.process = None
        self.running = False
        self.phase = "idle"
        self.run_dir = None
        self.random_active = False
        self.pause_state = "idle"
        self.completed = 0
        self.maximum = 0

        main = ttk.Frame(root, padding=18)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="SORTKING QA Automation", font=("Malgun Gothic", 18, "bold")).pack(anchor="w")
        ttk.Label(main, text="테스트 설정 · 실시간 로그 · 일시정지 / 재개 · 결과 보고서").pack(anchor="w", pady=(2, 14))

        settings = ttk.LabelFrame(main, text="테스트 설정", padding=12)
        settings.pack(fill="x")
        settings.columnconfigure(1, weight=1)
        self.mode = tk.StringVar(value=list(MODES)[1])
        self.count = tk.StringVar(value="100")
        self.seed = tk.StringVar(value="2026")
        ttk.Label(settings, text="테스트 항목").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=4)
        self.mode_input = ttk.Combobox(settings, textvariable=self.mode, values=list(MODES), state="readonly")
        self.mode_input.grid(row=0, column=1, columnspan=3, sticky="ew", pady=4)
        ttk.Label(settings, text="반복 횟수").grid(row=1, column=0, sticky="w", pady=4)
        self.count_input = ttk.Entry(settings, textvariable=self.count, width=12)
        self.count_input.grid(row=1, column=1, sticky="w")
        ttk.Label(settings, text="Random Seed").grid(row=1, column=2, padx=10)
        self.seed_input = ttk.Entry(settings, textvariable=self.seed, width=16)
        self.seed_input.grid(row=1, column=3, sticky="w")

        buttons = ttk.Frame(main)
        buttons.pack(fill="x", pady=12)
        self.start_btn = ttk.Button(buttons, text="테스트 실행", command=self.start)
        self.start_btn.pack(side="left", padx=(0, 8))
        self.pause_btn = ttk.Button(buttons, text="일시정지", command=self.pause, state="disabled")
        self.pause_btn.pack(side="left", padx=(0, 8))
        self.resume_btn = ttk.Button(buttons, text="이어서 실행", command=self.resume, state="disabled")
        self.resume_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = ttk.Button(buttons, text="완전 중단", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="결과 폴더 열기", command=self.open_results).pack(side="left")

        self.status = tk.StringVar(value="실행 대기")
        self.summary = tk.StringVar(value="TC 결과: 아직 실행하지 않음")
        ttk.Label(main, textvariable=self.status).pack(anchor="w")
        self.progress = ttk.Progressbar(main, mode="indeterminate")
        self.progress.pack(fill="x", pady=(4, 8))
        ttk.Label(main, textvariable=self.summary, font=("Malgun Gothic", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.game_summary = tk.StringVar(value="")
        self.game_label = ttk.Label(main, textvariable=self.game_summary,
                                    font=("Malgun Gothic", 10, "bold"),
                                    foreground="#a82020", wraplength=780)
        self.game_label.pack(anchor="w", pady=(0, 6))
        self.log = ScrolledText(main, wrap="word", font=("Consolas", 10), background="#18212a", foreground="#e2e8f0", insertbackground="white")
        self.log.pack(fill="both", expand=True)
        self.log.configure(state="disabled")
        self.root.after(80, self.poll)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def start(self):
        if self.running:
            return
        try:
            count = int(self.count.get())
            seed = int(self.seed.get())
            if not 1 <= count <= 10000:
                raise ValueError
        except ValueError:
            messagebox.showerror("입력 오류", "반복 횟수는 1~10000 사이 정수, Seed는 정수로 입력해 주세요.")
            return
        if not (ROOT / "test_sortking.py").is_file() or not (ROOT / "export_report.py").is_file():
            messagebox.showerror("파일 확인", "sortking_gui.py를 test_sortking.py 및 export_report.py와 같은 폴더에 넣어 주세요.")
            return
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            self.run_dir = RESULTS / "gui_runs" / stamp
            self.run_dir.mkdir(parents=True, exist_ok=False)
        except OSError as exc:
            messagebox.showerror("실행 오류", str(exc))
            return
        self.random_active = False
        self.pause_state = "idle"
        self.completed = 0
        self.maximum = count
        self.running = True
        self.phase = "test"
        self.stop_event.clear()
        self.update_pause_buttons()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.mode_input.configure(state="disabled")
        self.count_input.configure(state="disabled")
        self.seed_input.configure(state="disabled")
        self.status.set("테스트 실행 중")
        self.summary.set("TC 결과: 실행 중")
        self.game_summary.set("")
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(12)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        mode = self.mode.get()
        self.append(f"[START] {mode} | 반복 {count} | Seed {seed}\n")
        threading.Thread(target=self.worker, args=(MODES[mode], count, seed, self.run_dir), daemon=True).start()

    def launch(self, cmd, env):
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", bufsize=1, creationflags=flags)
        self.process = proc
        if self.stop_event.is_set():
            self.kill_tree(proc)
        try:
            with proc.stdout:
                for line in proc.stdout:
                    self.events.put(("log", line))
            return proc.wait()
        finally:
            self.process = None

    def worker(self, expression, count, seed, run_dir):
        try:
            xml = run_dir / "results.xml"
            env = os.environ.copy()
            env.update(QA_COUNT=str(count), QA_SEED=str(seed), PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", QA_PAUSE_FILE=str(run_dir / "pause.request"))
            cmd = [sys.executable, "-m", "pytest", "test_sortking.py", "-v", "-s", f"--junitxml={xml}"]
            if expression:
                cmd += ["-k", expression]
            code = self.launch(cmd, env)
            if self.stop_event.is_set() or code == 2:
                self.events.put(("done", ("중단됨 (보고서 자동 생성 안 함)", None)))
                return
            if code not in (0, 1) or not xml.exists():
                self.events.put(("done", (f"실행 오류 (종료 코드 {code})", None)))
                return
            total, counts = summarize(xml)
            faults = fault_verdicts(ET.parse(xml).findall(".//testcase"))
            if faults:
                gp = sum(r[4] == "PASS" for r in faults)
                gf = sum(r[4] == "FAIL" for r in faults)
                gu = sum(r[4] == "미확정" for r in faults)
                injected = sum(r[7] for r in faults)
                detected = sum(r[7] and r[4] == "FAIL" for r in faults)
                self.events.put(("game_summary", (
                    f"게임 판정 (결함 주입): PASS {gp} | FAIL {gf} (의도된 결함) | 미확정 {gu}"
                    f"\n자동화 결함 검출: {detected}/{injected}건", gf)))
                for _, label, expected, actual, verdict, detection, status, _ in faults:
                    self.events.put(("log", f"\n[게임 {verdict}] {label} | 기대 {expected}장 / 실제 {actual if actual is not None else '미확정'} | {detection} | TC {status}\n"))

            summary = f"전체 {total} | PASS {counts['PASS']} | FAIL {counts['FAIL']} | ERROR {counts['ERROR']} | SKIP {counts['SKIP']}"
            self.events.put(("summary", summary))
            if self.stop_event.is_set():
                self.events.put(("done", ("중단됨 (보고서 자동 생성 안 함)", summary)))
                return
            self.events.put(("phase", "report"))
            # 기존 export_report.py의 고정 XML 경로를 유지하되 이전 결과를 보관한다.
            latest = RESULTS / "results.xml"
            if latest.exists():
                shutil.copy2(latest, run_dir / "previous_results.xml")
            shutil.copy2(xml, latest)
            self.events.put(("log", "\n[REPORT] 엑셀 보고서 생성\n"))
            report_code = self.launch([sys.executable, "export_report.py"], env)
            if self.stop_event.is_set():
                status = "중단됨 (보고서 상태 확인 필요)"
            elif report_code != 0:
                status = "테스트 종료 / 엑셀 생성 실패"
            else:
                status = "테스트 완료 / 엑셀 생성 완료" if code == 0 else "실패 TC 있음 / 엑셀 생성 완료"
            self.events.put(("done", (status, summary)))
        except Exception as exc:
            self.events.put(("log", f"\n[ERROR] {exc}\n"))
            self.events.put(("done", ("실행 오류", None)))

    @staticmethod
    def kill_tree(proc):
        if proc.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            proc.terminate()

    def update_pause_buttons(self):
        active = self.running and self.random_active and not self.stop_event.is_set() and self.phase == "test"
        self.pause_btn.configure(state="normal" if active and self.pause_state == "idle" else "disabled")
        self.resume_btn.configure(state="normal" if active and self.pause_state == "paused" else "disabled")

    def pause(self):
        if not self.random_active or self.pause_state != "idle" or self.stop_event.is_set():
            return
        try:
            (self.run_dir / "pause.request").touch(exist_ok=True)
        except OSError as exc:
            messagebox.showerror("일시정지 오류", str(exc))
            return
        self.pause_state = "requested"
        self.update_pause_buttons()
        self.status.set("일시정지 요청 중 · 현재 조작 완료 후 정지")
        self.append("\n[CONTROL] 일시정지 요청\n")

    def resume(self):
        if self.pause_state != "paused" or self.stop_event.is_set():
            return
        try:
            (self.run_dir / "pause.request").unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror("이어서 실행 오류", str(exc))
            return
        self.pause_state = "resuming"
        self.update_pause_buttons()
        self.status.set("이어서 실행 요청 중")
        self.append("\n[CONTROL] 이어서 실행 요청\n")

    def handle_random_log(self, data):
        if self.stop_event.is_set():
            return
        match = re.fullmatch(r"\[QA_PROGRESS\] (\d+)/(\d+)", data.strip())
        if match:
            self.completed, self.maximum = map(int, match.groups())
            self.random_active = self.completed < self.maximum
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=self.maximum, value=self.completed)
            if self.pause_state == "idle":
                self.status.set(f"무작위 조작 {self.completed} / {self.maximum}회 완료")
            self.update_pause_buttons()
        elif data.strip() == "[QA_PAUSED]":
            self.pause_state = "paused"
            self.status.set(f"일시정지 · {self.completed} / {self.maximum}회 완료")
            self.update_pause_buttons()
        elif data.strip() == "[QA_RESUMED]":
            self.pause_state = "idle"
            self.status.set(f"이어서 실행 · {self.completed} / {self.maximum}회 완료")
            self.update_pause_buttons()
        elif data.strip() == "[QA_RANDOM_END]":
            self.random_active = False
            self.pause_state = "idle"
            self.update_pause_buttons()
            self.status.set(f"무작위 조작 종료 · {self.completed} / {self.maximum}회 완료")

    def stop(self):
        if not self.running:
            return
        self.stop_event.set()
        self.update_pause_buttons()
        self.stop_btn.configure(state="disabled")
        self.status.set("중단 요청 중")
        proc = self.process
        if proc is not None:
            threading.Thread(target=self.kill_tree, args=(proc,), daemon=True).start()

    def poll(self):
        for _ in range(200):
            try:
                kind, data = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self.append(data)
                self.handle_random_log(data)
            elif kind == "summary":
                self.summary.set(data)
            elif kind == "game_summary":
                message, failures = data
                self.game_summary.set(message)
                self.game_label.configure(foreground="#a82020" if failures else "#245B4A")
            elif kind == "phase":
                self.phase = data
                self.random_active = False
                self.update_pause_buttons()
                if not self.stop_event.is_set():
                    self.status.set("엑셀 보고서 생성 중")
                    self.progress.configure(mode="indeterminate")
                    self.progress.start(12)
            elif kind == "done":
                status, summary = data
                self.running = False
                self.phase = "idle"
                self.random_active = False
                self.pause_state = "idle"
                self.update_pause_buttons()
                self.progress.stop()
                if self.stop_event.is_set() and self.completed:
                    self.progress.configure(mode="determinate", maximum=self.maximum, value=self.completed)
                    status += f" · {self.completed}/{self.maximum}회 확인"
                else:
                    self.progress.configure(mode="determinate", maximum=100, value=100 if summary and not self.stop_event.is_set() else 0)
                self.status.set(status)
                self.summary.set(summary or "TC 결과: 미확정")
                self.start_btn.configure(state="normal")
                self.stop_btn.configure(state="disabled")
                self.mode_input.configure(state="readonly")
                self.count_input.configure(state="normal")
                self.seed_input.configure(state="normal")
        self.root.after(80, self.poll)

    def open_results(self):
        RESULTS.mkdir(exist_ok=True)
        if os.name == "nt":
            os.startfile(RESULTS)
        else:
            messagebox.showinfo("결과 폴더", str(RESULTS))

    def close(self):
        if self.running:
            messagebox.showinfo("실행 중", "완전 중단 버튼을 누른 후 실행이 종료되면 창을 닫아 주세요.")
            return
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    SortKingGUI(root)
    root.mainloop()
