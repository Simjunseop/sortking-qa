"""Build a Windows GUI executable with the existing Python QA engine.
Run this script inside the Sortking_QA folder on Windows.
Existing source and test results are not modified.
"""
import ast
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

ROOT = Path(__file__).resolve().parent
REQUIRED = ('sortking_gui.py', 'test_sortking.py', 'qa_pause.py', 'export_report.py')


def prepare_gui(source):
    old_root = 'ROOT = Path(__file__).resolve().parent'
    if source.count(old_root) != 1:
        raise ValueError('GUI ROOT 설정을 확인할 수 없습니다.')
    if source.count('[sys.executable,') != 2:
        raise ValueError('GUI 테스트/보고서 실행 코드를 확인할 수 없습니다.')
    tree = ast.parse(source)
    modes = next((n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'MODES' for t in n.targets)), None)
    if modes is None or '전체 테스트 (96 TC)' not in ast.literal_eval(modes.value):
        raise ValueError('96 TC GUI 업데이트를 먼저 적용해 주세요.')
    replacement = '''ROOT = (Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False) else Path(__file__).resolve().parent)


def external_python():
    if not getattr(sys, "frozen", False):
        return sys.executable
    configured = os.environ.get("SORTKING_PYTHON")
    config = ROOT / "python_path.txt"
    candidates = [configured]
    if config.is_file():
        candidates.append(config.read_text(encoding="utf-8").strip())
    candidates.append(shutil.which("python.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise RuntimeError("Python을 찾을 수 없습니다. Python을 설치하거나 python_path.txt에 python.exe 경로를 입력해 주세요.")


def launch_external(*args, **kwargs):
    if not (os.name == "nt" and getattr(sys, "frozen", False)):
        return subprocess.Popen(*args, **kwargs)
    # Reset the frozen application's DLL search directory for system Python.
    import ctypes
    set_directory = ctypes.windll.kernel32.SetDllDirectoryW
    set_directory.argtypes = [ctypes.c_wchar_p]
    set_directory.restype = ctypes.c_int
    if not set_directory(None):
        raise ctypes.WinError()
    try:
        env = kwargs.get("env")
        if env is not None:
            env = env.copy()
            env.pop("TCL_LIBRARY", None)
            env.pop("TK_LIBRARY", None)
            kwargs["env"] = env
        return subprocess.Popen(*args, **kwargs)
    finally:
        set_directory(str(sys._MEIPASS))
'''
    source = source.replace(old_root, replacement, 1)
    source = source.replace('[sys.executable,', '[external_python(),')
    if source.count('proc = subprocess.Popen(cmd,') != 1:
        raise ValueError('GUI subprocess 실행 부분을 확인할 수 없습니다.')
    source = source.replace('proc = subprocess.Popen(cmd,', 'proc = launch_external(cmd,', 1)
    compile(source, 'sortking_gui_packaged.py', 'exec')
    return source


def main():
    if os.name != 'nt':
        raise RuntimeError('Windows PC에서 실행해 주세요.')
    for name in REQUIRED:
        if not (ROOT / name).is_file():
            raise FileNotFoundError(f'필수 파일 없음: {name}')
    for module in ('PyInstaller', 'pytest', 'playwright', 'openpyxl', 'tkinter'):
        if importlib.util.find_spec(module) is None:
            raise RuntimeError(f'필수 모듈 없음: {module}. 먼저 설치해 주세요.')
    source = prepare_gui((ROOT / REQUIRED[0]).read_text(encoding='utf-8-sig'))
    for name in REQUIRED[1:]:
        compile((ROOT / name).read_text(encoding='utf-8-sig'), name, 'exec')
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    output = ROOT / 'dist' / f'SortKing_QA_{stamp}'
    output.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='sortking_build_') as tmp:
        work = Path(tmp)
        entry = work / 'sortking_gui_packaged.py'
        entry.write_text(source, encoding='utf-8')
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed', '--name', 'SortKing_QA', '--distpath', str(work / 'dist'), '--workpath', str(work / 'build'), '--specpath', str(work), str(entry)], cwd=work, check=True)
        bundle = work / 'dist' / 'SortKing_QA'
        if not (bundle / 'SortKing_QA.exe').is_file():
            raise RuntimeError('EXE 생성 결과를 찾지 못했습니다.')
        for name in REQUIRED[1:]:
            shutil.copy2(ROOT / name, bundle / name)
        (bundle / 'python_path.txt').write_text(str(Path(sys.executable).resolve()), encoding='utf-8')
        (bundle / 'README.txt').write_text('SortKing QA Automation\n\nRun SortKing_QA.exe. Keep all files in this folder.\nThis GUI executable uses an external Python QA engine.\nOn another Windows PC: install Python, then run:\n  python -m pip install pytest playwright openpyxl\n  python -m playwright install chromium\nUpdate or remove python_path.txt if it points to another PC.\nInternet access to the SortKing game is required.\nTest results are saved in test_results beside the executable.\n', encoding='utf-8')
        shutil.copytree(bundle, output)
    print(f'\nEXE 빌드 완료: {output / "SortKing_QA.exe"}')
    print('기존 소스 및 test_results는 변경하지 않았습니다.')
    print('배포 시 EXE와 같은 폴더의 파일을 함께 유지하세요.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'빌드 실패: {exc}', file=sys.stderr)
        sys.exit(1)
