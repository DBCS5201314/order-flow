from copy import deepcopy
from pathlib import Path
import tomllib
import pytest
from PySide6.QtWidgets import QFileDialog
from app.models.document import blank
from app.services.config import Config
from app.storage.toml_store import Store,read
from app.views.main_window import MainWindow


@pytest.fixture
def window(qtbot,tmp_path):
    config=Config(tmp_path/'cfg');config.values['language']='zh_CN'
    w=MainWindow(config,False)
    def clean(obj):
        for s in obj.sessions:s.controller.saved=deepcopy(s.controller.data)
    qtbot.addWidget(w,before_close_func=clean);w.show();qtbot.wait(20)
    yield w
    clean(w);w.close()


@pytest.mark.parametrize('filename',['项目','项目.ofd','项目.OFD'])
def test_native_save_suffix_and_roundtrip(window,tmp_path,monkeypatch,filename):
    w=window;order=w.controller.add('orders',name='server');text=w.controller.add('text_blocks',order,name='port')
    w.controller.update('text_blocks',text,'content','8080');selected=tmp_path/filename;dialogs=[]
    def choose(*args,**kwargs):dialogs.append(args);return str(selected),''
    monkeypatch.setattr(QFileDialog,'getSaveFileName',choose)
    assert w.save()
    actual=selected if selected.suffix else selected.with_suffix('.ofd')
    assert w.store.path==actual and read(actual)[0]==w.controller.data
    assert Path(dialogs[0][2]).suffix=='.ofd' and dialogs[0][3]=='Order Flow (*.ofd)'
    assert actual.name in w.tabs.tabText(w.tabs.currentIndex())


def test_toml_project_is_not_adapted_but_manual_rename_opens(window,tmp_path,monkeypatch):
    w=window;old=tmp_path/'old.toml';Store().save(blank(),old);raw=old.read_bytes();before=deepcopy(w.controller.data)
    errors=[];monkeypatch.setattr(w,'error',errors.append)
    assert not w.open_path(old) and errors and w.controller.data==before
    assert old.read_bytes()==raw and not old.with_suffix('.ofd').exists()
    renamed=old.with_suffix('.ofd');old.rename(renamed)
    assert w.open_path(renamed) and w.store.path==renamed and renamed.read_bytes()==raw


def test_invalid_configuration_renamed_ofd_does_not_replace_project(window,tmp_path,monkeypatch):
    w=window;before=deepcopy(w.controller.data);config=tmp_path/'configuration.ofd'
    config.write_text('[server]\nport = 8080\n',encoding='utf-8');errors=[]
    monkeypatch.setattr(w,'error',errors.append)
    assert not w.open_path(config) and errors and w.controller.data==before
    assert config.read_text(encoding='utf-8')=='[server]\nport = 8080\n'


def test_project_save_does_not_create_toml_files(window,tmp_path,monkeypatch):
    w=window;path=tmp_path/'wrong.toml';messages=[]
    monkeypatch.setattr(w,'error',messages.append)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert not w.save() and messages and w.store.path is None and not path.exists()


def test_open_dialog_only_shows_ofd_projects(window,monkeypatch):
    dialogs=[]
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**k:dialogs.append(a) or ('',''))
    window.open_dialog()
    assert dialogs[0][3]=='Order Flow (*.ofd)'
    assert '未命名.ofd' in window.tabs.tabText(window.tabs.currentIndex())


def test_export_ofd_as_plain_toml_no_config_name_and_source_unchanged(window,tmp_path,monkeypatch):
    w=window;order=w.controller.add('orders',name='server');block=w.controller.add('text_blocks',order,name='port')
    w.controller.update('text_blocks',block,'content','8080')
    source=tmp_path/'server.ofd';w.controller.load(w.store.save(w.controller.data,source))
    original=source.read_bytes();before=deepcopy(w.controller.data);dialogs=[]
    def choose(*args,**kwargs):dialogs.append(args);return str(args[2]),''
    monkeypatch.setattr(QFileDialog,'getSaveFileName',choose)
    assert w.export_config()
    target=tmp_path/'server.toml'
    assert Path(dialogs[0][2])==target and target.exists() and not (tmp_path/'server.config.toml').exists()
    assert tomllib.loads(target.read_text(encoding='utf-8'))=={'server':{'port':8080}}
    assert source.read_bytes()==original and w.store.path==source and w.controller.data==before and not w.controller.dirty


def test_tutorial_name_and_save_default_use_ofd(window,monkeypatch):
    w=window;w.open_tutorial('en');dialogs=[]
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:dialogs.append(a) or ('',''))
    assert w.document_label.endswith('.ofd') and not w.save()
    assert Path(dialogs[0][2]).suffix=='.ofd'
