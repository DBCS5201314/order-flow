"""Current-user Windows desktop shortcut; never used by source runs or smoke tests."""
import base64
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from PySide6.QtCore import QStandardPaths


# All paths are data in the environment, never interpolated into PowerShell code.
_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$link = $env:ORDER_FLOW_SHORTCUT
$target = $env:ORDER_FLOW_EXE
$marker = 'Order Flow managed desktop shortcut'
$status = 'created'
if (Test-Path -LiteralPath $link) {
    $old = $shell.CreateShortcut($link)
    if ($old.Description -ne $marker) {
        Write-Output 'preserved'
        exit 0
    }
    if ($old.TargetPath -eq $target -and $old.WorkingDirectory -eq (Split-Path -LiteralPath $target)) {
        Write-Output 'existing'
        exit 0
    }
    $status = 'updated'
}
$shortcut = $shell.CreateShortcut($env:ORDER_FLOW_SHORTCUT_TEMP)
$shortcut.TargetPath = $target
$shortcut.WorkingDirectory = Split-Path -LiteralPath $target
$shortcut.Arguments = ''
$shortcut.IconLocation = $target + ',0'
$shortcut.Description = $marker
$shortcut.WindowStyle = 1
$shortcut.Save()
Write-Output $status
'''


def supported():
    return sys.platform=='win32' and bool(getattr(sys,'frozen',False)) and '--smoke-test' not in sys.argv


def desktop_shortcut_path():
    location = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    if not location:
        raise OSError('Windows desktop location is unavailable')
    return Path(location)/'Order Flow.lnk'


def notify_desktop(path,created=False):
    """Notify Explorer about this link and folder, without resetting the icon cache."""
    if sys.platform!='win32':
        return False
    try:
        notify = ctypes.WinDLL('shell32',use_last_error=True).SHChangeNotify
        notify.argtypes = [ctypes.c_long,ctypes.c_uint,ctypes.c_void_p,ctypes.c_void_p]
        notify.restype = None
        # Unicode paths + FLUSHNOWAIT: dispatch promptly without waiting on Explorer.
        flags = 0x0005 | 0x2000
        link = ctypes.c_wchar_p(str(path))
        folder = ctypes.c_wchar_p(str(Path(path).parent))
        notify(0x0002 if created else 0x2000,flags,ctypes.cast(link,ctypes.c_void_p),None)
        notify(0x1000,flags,ctypes.cast(folder,ctypes.c_void_p),None)
        return True
    except (OSError,AttributeError):
        return False


def ensure_desktop_shortcut(config):
    if not config.get('desktop_shortcut'):
        return 'disabled'
    if not supported():
        return 'unsupported'
    executable = Path(sys.executable).resolve()
    if not executable.is_file() or executable.suffix.lower()!='.exe':
        raise OSError('Windows executable not found')
    link = desktop_shortcut_path()
    desktop = link.parent
    desktop.mkdir(parents=True,exist_ok=True)
    temporary = desktop/('.order-flow-'+uuid4().hex+'.lnk')
    environment = os.environ.copy()
    environment.update(ORDER_FLOW_EXE=str(executable),ORDER_FLOW_SHORTCUT=str(link),
                       ORDER_FLOW_SHORTCUT_TEMP=str(temporary))
    powershell = Path(environment.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    encoded = base64.b64encode(_SCRIPT.encode('utf-16le')).decode('ascii')
    try:
        try:
            result = subprocess.run([str(powershell),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                env=environment,check=True,capture_output=True,stdin=subprocess.DEVNULL,timeout=20,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:
            raise OSError('Windows desktop shortcut creation timed out.') from None
        except subprocess.CalledProcessError as exc:
            raise OSError(f'Windows desktop shortcut creation failed (exit code {exc.returncode}).') from None
        status = result.stdout.decode('ascii').strip()
        if status in ('existing','preserved'):
            notify_desktop(link)
            return status
        if status not in ('created','updated') or not temporary.is_file() or temporary.stat().st_size==0:
            raise OSError('Desktop shortcut creation did not complete')
        # A same-directory rename leaves no partial shortcut if COM or PowerShell fails.
        os.replace(temporary,link)
        notify_desktop(link,created=status=='created')
        return status
    finally:
        temporary.unlink(missing_ok=True)


def command_report(config,path=None):
    """Noninteractive build step: respect real user settings, report optional failure."""
    code = 0
    try:
        result = dict(status=ensure_desktop_shortcut(config))
    except Exception as exc:
        result = dict(status='failed',error=str(exc))
        code = 1
    if supported():
        result['executable'] = str(Path(sys.executable).resolve())
        try:
            link = desktop_shortcut_path()
            result['shortcut'] = str(link)
            result['exists'] = link.is_file()
        except OSError:
            result['exists'] = False
    if path:
        Path(path).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return code
