from copy import deepcopy
from pathlib import Path
import shutil
import pytest
from PySide6.QtWidgets import QFileDialog
from app.services import file_locations as locations
from app.services.config import Config
from app.storage.toml_store import Store
from app.views.main_window import MainWindow


def test_default_is_absolute_documents_independent_of_cwd(tmp_path,monkeypatch):
    application=tmp_path/'application';application.mkdir();monkeypatch.chdir(application)
    monkeypatch.setattr(locations,'application_directories',lambda:[application])
    assert locations.suggested_output('New.ofd')==tmp_path/'Documents'/'Order Flow'/'New.ofd'
    assert locations.suggested_output('New.md').is_absolute()


def test_internal_sources_go_to_documents_external_sources_stay_near_project(tmp_path,monkeypatch):
    application=tmp_path/'application';application.mkdir()
    external=tmp_path/'work';external.mkdir()
    monkeypatch.setattr(locations,'application_directories',lambda:[application])
    assert locations.suggested_output('x.md',application/'x.ofd').parent==tmp_path/'Documents'/'Order Flow'
    assert locations.suggested_output('x.md',external/'x.ofd').parent==external
    # A similarly named sibling directory is not inside the application.
    sibling=tmp_path/'application-other';sibling.mkdir()
    assert not locations.in_application_directory(sibling/'x.ofd')


def test_frozen_executable_and_extraction_paths_are_both_unsafe(tmp_path,monkeypatch):
    executable=tmp_path/'app'/'Order Flow.exe';bundle=tmp_path/'_MEI123'
    monkeypatch.setattr(locations.sys,'frozen',True,raising=False)
    monkeypatch.setattr(locations.sys,'executable',str(executable))
    monkeypatch.setattr(locations.sys,'_MEIPASS',str(bundle),raising=False)
    assert locations.in_application_directory(executable.parent/'user.ofd')
    assert locations.in_application_directory(bundle/'assets'/'user.ofd')
    assert not locations.in_application_directory(tmp_path/'Documents'/'file.ofd')


@pytest.mark.parametrize('name',['../escape.ofd',r'..\escape.ofd','CON.ofd','x:y?.md','..'])
def test_names_cannot_escape_default_folder_and_are_windows_compatible(name,tmp_path):
    result=locations.suggested_output(name)
    assert result.parent==tmp_path/'Documents'/'Order Flow'
    assert not any(c in result.name for c in '<>:"/\\|?*')
    assert result.name.split('.')[0].upper()!='CON'


def test_no_silent_fallback_to_cwd_on_permission_error(tmp_path,monkeypatch):
    def fail(*args,**kwargs):raise PermissionError('Documents denied')
    monkeypatch.setattr(Path,'mkdir',fail)
    with pytest.raises(PermissionError):locations.suggested_output('safe.ofd')


@pytest.fixture
def window(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    def clean(obj):
        for s in obj.sessions:s.controller.saved=deepcopy(s.controller.data)
    qtbot.addWidget(w,before_close_func=clean);w.show();qtbot.wait(20)
    yield w
    clean(w);w.close()


@pytest.mark.parametrize('command,suffix',[('save','.ofd'),('export_markdown','.md'),('export_config','.toml')])
def test_new_document_and_export_survive_application_folder_removal(window,tmp_path,monkeypatch,command,suffix):
    application=tmp_path/'app';application.mkdir();monkeypatch.chdir(application)
    monkeypatch.setattr(locations,'application_directories',lambda:[application])
    w=window;w.controller.add('orders',name='server')
    chosen=[]
    def select(*args,**kwargs):
        chosen.append(Path(args[2]));return str(chosen[-1]),''
    monkeypatch.setattr(QFileDialog,'getSaveFileName',select)
    assert getattr(w,command)()
    result=chosen[0];before=result.read_bytes()
    assert result.parent==tmp_path/'Documents'/'Order Flow' and result.name.endswith(suffix)
    monkeypatch.chdir(tmp_path);shutil.rmtree(application)
    assert result.read_bytes()==before
    if command!='save':assert w.store.path is None and w.controller.dirty


def test_tutorial_copy_internal_save_as_and_cancel_do_not_move_original(window,tmp_path,monkeypatch):
    w=window;application=tmp_path/'app';application.mkdir()
    monkeypatch.setattr(locations,'application_directories',lambda:[application])
    chosen=[]
    def cancel(*args,**kwargs):chosen.append(Path(args[2]));return '',''
    monkeypatch.setattr(QFileDialog,'getSaveFileName',cancel)
    w.open_tutorial('en');assert not w.save()
    assert chosen[-1].parent==tmp_path/'Documents'/'Order Flow'
    source=application/'old.ofd';Store().save(w.controller.data,source);original=source.read_bytes()
    w.open_path(source);assert not w.save(True)
    assert chosen[-1].parent==tmp_path/'Documents'/'Order Flow'
    assert source.read_bytes()==original and w.store.path==source


def test_directory_failure_reports_error_without_changing_document(window,tmp_path,monkeypatch):
    w=window;before=deepcopy(w.controller.data);messages=[]
    monkeypatch.setattr(w,'error',messages.append)
    def fail(*args,**kwargs):raise PermissionError('denied')
    monkeypatch.setattr('app.views.main_window.suggested_output',fail)
    for command in [w.save,w.export_config,w.export_markdown]:assert not command()
    assert len(messages)==3 and w.controller.data==before and w.store.path is None


def test_first_open_and_import_start_outside_application(tmp_path,qtbot,monkeypatch):
    from app.views.transfer import Transfer,add_picture
    application=tmp_path/'App'
    application.mkdir()
    monkeypatch.chdir(application)
    monkeypatch.setattr(locations,'application_directories',lambda:[application])
    w=MainWindow(Config(tmp_path/'cfg'),False)
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj.controller,'saved',deepcopy(obj.controller.data)))
    calls=[]
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**k:calls.append(Path(a[2])) or ('',''))
    w.open_dialog()
    w.open_tutorial('zh_CN')
    w.open_dialog()
    Transfer(w).run()
    Transfer(w,False,'toml').run()
    add_picture(w)
    assert calls==[tmp_path/'Documents'/'Order Flow']*5
    assert calls[0].is_dir()
    w.store.path=application/'example.ofd'
    w.open_dialog()
    assert calls[-1]==calls[0]
    folder=tmp_path/'My Projects'
    folder.mkdir()
    w.store.path=folder/'my.ofd'
    w.open_dialog()
    assert calls[-1]==folder
