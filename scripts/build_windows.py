"""Shared Windows build driver; never needs changing a machine execution policy."""
import json
from pathlib import Path
import subprocess
import sys
from check_build_environment import check_environment


def main():
    check_environment()
    root = Path(__file__).resolve().parents[1]
    def run(*args,timeout=None):
        subprocess.run(list(args),cwd=root,check=True,timeout=timeout)
    run(sys.executable,'-m','pytest','-q','--junitxml=test-results-windows.xml')
    run(sys.executable,'scripts/make_icon.py')
    run(sys.executable,'-m','PyInstaller','--noconfirm','--clean','OrderFlow.spec')
    for name,relative in [('onefile','dist/Order Flow.exe'),('onedir','dist/Order Flow/Order Flow.exe')]:
        exe = root/relative
        if exe.read_bytes()[:2] != b'MZ':
            raise RuntimeError(f'不是实际 Windows PE 文件：{exe}')
        report = root/f'smoke-{name}.json'
        report.unlink(missing_ok=True)
        run(str(exe),'--smoke-test',str(report),timeout=120)
        result = json.loads(report.read_text(encoding='utf-8'))
        if result.get('status') != 'passed' or not result.get('frozen'):
            raise RuntimeError(f'EXE 冒烟失败：{report}')
        network_report=root/f'smoke-network-{name}.json'
        network_report.unlink(missing_ok=True)
        run(str(exe),'--network-smoke-test',str(network_report),timeout=60)
        network=json.loads(network_report.read_text(encoding='utf-8'))
        if network.get('status')!='passed' or not network.get('frozen'):
            raise RuntimeError(f'EXE 联机冒烟失败：{network_report}')
    # Desktop setup is optional: restricted desktops must not invalidate working EXEs.
    shortcut_report = root/'desktop-shortcut.json'
    shortcut_report.unlink(missing_ok=True)
    try:
        run(str(root/'dist/Order Flow.exe'),'--create-desktop-shortcut',str(shortcut_report),timeout=30)
    except (OSError,subprocess.SubprocessError):
        print('EXEs passed all checks. Desktop shortcut could not be created; see desktop-shortcut.json if available.')
    else:
        print('Desktop shortcut step completed (respects the saved preference).')
    print('Built dist/Order Flow.exe and the dist/Order Flow folder.')


if __name__ == '__main__':
    main()
