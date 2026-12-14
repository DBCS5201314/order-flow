import base64
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import pytest
from app.services.config import Config
from app.services import desktop_shortcut as shortcuts


@pytest.fixture
def windows(tmp_path,monkeypatch):
    exe=tmp_path/'build 中文 $(literal)'/'Order Flow.exe';exe.parent.mkdir();exe.write_bytes(b'MZ-fake-test-target')
    desktop=tmp_path/'redirected 中文 Desktop';cfg=Config(tmp_path/'cfg')
    monkeypatch.setattr(shortcuts,'sys',SimpleNamespace(platform='win32',frozen=True,argv=['app'],executable=str(exe)))
    monkeypatch.setattr(shortcuts,'QStandardPaths',SimpleNamespace(DesktopLocation=1,writableLocation=lambda _:str(desktop)))
    cfg.shell_notifications=[]
    monkeypatch.setattr(shortcuts,'notify_desktop',lambda path,created=False:cfg.shell_notifications.append((path,created)))
    return cfg,exe,desktop


@pytest.mark.parametrize('enabled,platform,frozen,args,expected',[
    (False,'win32',True,[],'disabled'),(True,'linux',True,[],'unsupported'),
    (True,'win32',False,[],'unsupported'),(True,'win32',True,['--smoke-test'],'unsupported')])
def test_no_desktop_side_effect_when_disabled_source_nonwindows_or_smoke(windows,monkeypatch,enabled,platform,frozen,args,expected):
    cfg,exe,desktop=windows;cfg.values['desktop_shortcut']=enabled
    monkeypatch.setattr(shortcuts,'sys',SimpleNamespace(platform=platform,frozen=frozen,argv=args,executable=str(exe)))
    monkeypatch.setattr(shortcuts.subprocess,'run',lambda *a,**k:pytest.fail('PowerShell must not run'))
    assert shortcuts.ensure_desktop_shortcut(cfg)==expected and not desktop.exists()


@pytest.mark.parametrize('status',['created','updated'])
def test_redirected_unicode_desktop_uses_exe_not_temp_and_keeps_paths_out_of_code(windows,monkeypatch,status):
    cfg,exe,desktop=windows;desktop.mkdir();link=desktop/'Order Flow.lnk'
    if status=='updated':link.write_bytes(b'old-managed-link')
    def run(command,**options):
        env=options['env'];script=base64.b64decode(command[-1]).decode('utf-16le')
        assert str(exe) not in script and str(desktop) not in script
        assert env['ORDER_FLOW_EXE']==str(exe) and env['ORDER_FLOW_SHORTCUT']==str(link)
        assert options.get('shell',False) is False
        Path(env['ORDER_FLOW_SHORTCUT_TEMP']).write_bytes(b'COM-generated-link')
        return SimpleNamespace(stdout=status.encode()+b'\r\n')
    monkeypatch.setattr(shortcuts.subprocess,'run',run)
    assert shortcuts.ensure_desktop_shortcut(cfg)==status
    assert link.read_bytes()==b'COM-generated-link' and list(desktop.iterdir())==[link]
    assert cfg.shell_notifications==[(link,status=='created')]


@pytest.mark.parametrize('status',['existing','preserved'])
def test_existing_shortcut_is_not_replaced_when_backend_reports_unchanged(windows,monkeypatch,status):
    cfg,exe,desktop=windows;desktop.mkdir();link=desktop/'Order Flow.lnk';link.write_bytes(b'user-link')
    monkeypatch.setattr(shortcuts.subprocess,'run',lambda *a,**k:SimpleNamespace(stdout=status.encode()))
    assert shortcuts.ensure_desktop_shortcut(cfg)==status and link.read_bytes()==b'user-link'
    assert list(desktop.iterdir())==[link]
    assert cfg.shell_notifications==[(link,False)]


@pytest.mark.parametrize('error',[subprocess.CalledProcessError(1,['powershell']),subprocess.TimeoutExpired(['powershell'],20)])
def test_failed_com_or_timeout_preserves_previous_link_and_cleans_partial_file(windows,monkeypatch,error):
    cfg,exe,desktop=windows;desktop.mkdir();link=desktop/'Order Flow.lnk';link.write_bytes(b'previous')
    def fail(*args,**kwargs):
        Path(kwargs['env']['ORDER_FLOW_SHORTCUT_TEMP']).write_bytes(b'partial')
        raise error
    monkeypatch.setattr(shortcuts.subprocess,'run',fail)
    with pytest.raises(OSError) as failure:shortcuts.ensure_desktop_shortcut(cfg)
    assert 'EncodedCommand' not in str(failure.value)
    assert link.read_bytes()==b'previous' and list(desktop.iterdir())==[link]


def test_backend_cannot_publish_an_empty_shortcut(windows,monkeypatch):
    cfg,exe,desktop=windows
    def empty(*a,**kw):
        Path(kw['env']['ORDER_FLOW_SHORTCUT_TEMP']).touch()
        return SimpleNamespace(stdout=b'created')
    monkeypatch.setattr(shortcuts.subprocess,'run',empty)
    with pytest.raises(OSError):shortcuts.ensure_desktop_shortcut(cfg)
    assert list(desktop.iterdir())==[]


def test_disabled_preference_survives_reload_and_command_error_is_reported(tmp_path,monkeypatch):
    cfg=Config(tmp_path/'cfg');assert cfg.get('desktop_shortcut') is True
    cfg.values['desktop_shortcut']=False;cfg.save()
    assert Config(cfg.root).get('desktop_shortcut') is False
    report=tmp_path/'report.json'
    assert shortcuts.command_report(Config(cfg.root),report)==0
    assert json.loads(report.read_text(encoding='utf-8'))['status']=='disabled'
    def fail(config):raise OSError('desktop read only')
    monkeypatch.setattr(shortcuts,'ensure_desktop_shortcut',fail)
    assert shortcuts.command_report(cfg,report)==1
    result=json.loads(report.read_text(encoding='utf-8'))
    assert result['status']=='failed' and 'read only' in result['error']


def test_windows_shell_is_notified_for_unicode_link_and_its_desktop(tmp_path,monkeypatch):
    import ctypes
    calls=[]
    class Notification:
        def __call__(self,event,flags,item,other):
            calls.append((event,flags,ctypes.wstring_at(item),other))
    notifier=Notification()
    monkeypatch.setattr(shortcuts,'sys',SimpleNamespace(platform='win32'))
    monkeypatch.setattr(ctypes,'WinDLL',lambda *a,**k:SimpleNamespace(SHChangeNotify=notifier),raising=False)
    path=tmp_path/'桌面'/'Order Flow.lnk'
    assert shortcuts.notify_desktop(path,created=True)
    assert calls==[(0x0002,0x2005,str(path),None),(0x1000,0x2005,str(path.parent),None)]
    calls.clear()
    assert shortcuts.notify_desktop(path)
    assert calls[0]==(0x2000,0x2005,str(path),None)
