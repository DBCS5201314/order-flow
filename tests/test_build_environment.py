import pytest
from scripts.check_build_environment import errors_for


def regular(**changes):
    info=dict(version=[3,13],implementation='cpython',bits=64,platform='win32',
              wheel_platform='win-amd64',free_threaded=False)
    info.update(changes)
    return info


@pytest.mark.parametrize('version',[[3,11],[3,12],[3,13],[3,14]])
def test_standard_supported_windows_python(version):
    assert errors_for(regular(version=version)) == []


@pytest.mark.parametrize('changes,expected',[
    ({'free_threaded':True},'free-threaded'),
    ({'wheel_platform':'win-arm64'},'ARM64'),
    ({'bits':32,'wheel_platform':'win32'},'32-bit'),
    ({'version':[3,15]},'3.15'),
    ({'implementation':'pypy'},'CPython'),
    ({'platform':'linux','wheel_platform':'linux-x86_64'},'on Windows'),
])
def test_distinguishes_unsupported_interpreters(changes,expected):
    assert any(expected in error for error in errors_for(regular(**changes)))


def test_selection_skips_free_threaded_default_and_uses_regular():
    from scripts.prepare_windows_environment import choose_candidate
    visited = []
    def inspect(command):
        visited.append(command)
        return regular(free_threaded=command == ['default-python'])
    assert choose_candidate([['default-python'],['py','-3.13']],inspect) == ['py','-3.13']
    assert visited == [['default-python'],['py','-3.13']]


def test_selection_falls_back_from_missing_and_arm64():
    from scripts.prepare_windows_environment import choose_candidate
    def inspect(command):
        if command == ['missing']: raise FileNotFoundError()
        if command == ['arm64']: return regular(wheel_platform='win-arm64')
        return regular(version=[3,12])
    assert choose_candidate([['missing'],['arm64'],['regular-312']],inspect) == ['regular-312']


def test_selection_without_regular_interpreter_gives_actionable_reason():
    from scripts.prepare_windows_environment import choose_candidate
    with pytest.raises(RuntimeError,match='free-threaded'):
        choose_candidate([['only-313t']],lambda command:regular(free_threaded=True))


def test_selection_accepts_users_only_python314_and_skips_missing_older_versions():
    from scripts.prepare_windows_environment import choose_candidate
    def inspect(command):
        if command[0]=='py':raise FileNotFoundError()
        return regular(version=[3,14])
    assert choose_candidate([['py','-3.13'],['py','-3.12'],['Python314/python.exe']],inspect)==['Python314/python.exe']


def test_candidates_probe_explicit_python314_before_older_launchers(monkeypatch):
    from scripts import prepare_windows_environment as module
    monkeypatch.delenv('pythonLocation',raising=False)
    monkeypatch.setattr(module.shutil,'which',lambda name:'py.exe' if name=='py' else None)
    assert module.candidates()[:4]==[['py.exe','-3.14'],['py.exe','-3.13'],['py.exe','-3.12'],['py.exe','-3.11']]


def test_python314_free_threaded_is_still_rejected():
    assert any('free-threaded' in error for error in errors_for(regular(version=[3,14],free_threaded=True)))
