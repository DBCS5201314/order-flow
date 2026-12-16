from copy import deepcopy
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QFile
from PySide6.QtWidgets import QFileDialog,QMessageBox,QLineEdit,QPushButton,QAbstractItemView
from app.models.document import blank
from app.services.config import Config
from app.storage import toml_store as storage
from app.views import project_files as ui
from app.views.main_window import MainWindow


def denied(code=5):
    exc=PermissionError('access denied')
    exc.winerror=code
    return exc


@pytest.mark.parametrize('code',[5,32,33])
def test_retry_verified_project_once_without_duplicate_backups(monkeypatch,tmp_path,code):
    path=tmp_path/'项目.ofd'
    s=storage.Store()
    d=s.save(blank(),path)
    d['metadata']['editing_seconds']=123
    original=storage.os.replace
    calls=[]; backups=[]
    def busy(src,dst):
        calls.append(src)
        if len(calls)<3:raise denied(code)
        original(src,dst)
    monkeypatch.setattr(storage.os,'replace',busy)
    monkeypatch.setattr(storage,'sleep',lambda delay:None)
    result=s.save(d,backup=backups.append)
    assert len(calls)==3 and len(set(calls))==1 and backups==[path]
    assert storage.Store().open(path)==result and result['metadata']['editing_seconds']==123


@pytest.mark.parametrize('case',['existing','new','force','locked','disk'])
def test_failed_commit_does_not_destroy_or_overwrite(monkeypatch,tmp_path,case):
    path=tmp_path/'project.ofd'
    s=storage.Store()
    d=s.save(blank(),path)
    original=path.read_bytes()
    target=tmp_path/'copy.ofd' if case=='new' else path
    attempts=[]
    def busy(src,dst):
        attempts.append(dst)
        if case=='disk':raise OSError('disk full')
        raise denied()
    def wait(delay):
        if case!='locked':target.write_bytes(b'external')
    monkeypatch.setattr(storage.os,'replace',busy)
    monkeypatch.setattr(storage,'sleep',wait)
    with pytest.raises(OSError if case in ('locked','disk') else storage.ConflictError):
        s.save(d,target,save_as=case=='new',force=case=='force')
    assert len(attempts)==(6 if case=='locked' else 1)
    assert target.read_bytes()==(original if case in ('locked','disk') else b'external')
    assert s.path==path and not list(tmp_path.glob('*.tmp'))
    if case=='new':assert path.read_bytes()==original


@pytest.fixture
def window(tmp_path,qtbot):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    qtbot.addWidget(w,before_close_func=lambda win:setattr(win.controller,'saved',deepcopy(win.controller.data)))
    w.show()
    return w


@pytest.mark.parametrize('saving',[True,False])
def test_picker_delete_only_selected_file(window,qtbot,tmp_path,monkeypatch,saving):
    target=tmp_path/'example.ofd'
    storage.Store().save(blank(),target)
    calls=[]
    monkeypatch.setattr(ui,'trash_project',lambda w,d,p:calls.append(p) or True)
    dialog=QFileDialog(window)
    dialog.setOption(QFileDialog.DontUseNativeDialog)
    dialog.setAcceptMode(QFileDialog.AcceptSave if saving else QFileDialog.AcceptOpen)
    dialog.setDirectory(str(tmp_path))
    controls=ui.PickerControls(window,saving)
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance()
    app.installEventFilter(controls)
    try:
        dialog.show()
        qtbot.waitUntil(lambda:bool(controls.views))
        view=next(v for v in controls.views if v.isVisible())
        qtbot.waitUntil(lambda:view.model().rowCount(view.rootIndex())>=2)
        index=view.model().index(str(target))
        view.setCurrentIndex(index)
        qtbot.waitUntil(lambda:controls.trash.isEnabled(),timeout=2000)
        assert 'example.ofd' in controls.preview.text()
        edit=controls.editor
        edit.setFocus()
        qtbot.keyClick(edit,Qt.Key_Delete)
        assert not calls
        view.setCurrentIndex(index)
        view.setFocus()
        qtbot.keyClick(view,Qt.Key_Delete)
        assert calls==[target]
        view.setCurrentIndex(index)
        view.selectionModel().select(index,view.selectionModel().SelectionFlag.Select|view.selectionModel().SelectionFlag.Rows)
        qtbot.mouseClick(controls.trash,Qt.LeftButton)
        assert calls==[target,target]
    finally:
        app.removeEventFilter(controls)
        dialog.reject()


def test_trash_cancel_protected_and_unsupported(window,tmp_path,monkeypatch):
    path=tmp_path/'example.ofd'
    storage.Store().save(blank(),path)
    messages=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:messages.append(args))
    monkeypatch.setattr(QFile,'supportsMoveToTrash',lambda:True)
    monkeypatch.setattr(QMessageBox,'exec',lambda box:box.reject())
    assert not ui.trash_project(window,window,path) and path.exists() and not messages
    window.store.path=path
    assert not ui.trash_project(window,window,path) and path.exists() and len(messages)==1
    window.store.path=None
    monkeypatch.setattr(QFile,'supportsMoveToTrash',lambda:False)
    assert not ui.trash_project(window,window,path) and path.exists() and len(messages)==2


def test_retry_cancel_and_save_as_from_access_prompt(window,tmp_path,monkeypatch):
    w=window
    path=tmp_path/'original.ofd'
    new=tmp_path/'other.ofd'
    w.controller.load(w.store.save(blank(),path))
    raw=path.read_bytes()
    w.controller.add('orders',name='unsaved')
    real=w.store.save
    def locked(data,dest,*args):
        if not dest:raise denied()
        return real(data,dest,*args)
    monkeypatch.setattr(w.store,'save',locked)
    choices=iter(['retry','cancel','other'])
    monkeypatch.setattr(ui,'access_prompt',lambda *args:next(choices))
    monkeypatch.setattr(ui,'choose',lambda *args:str(new))
    assert not w.save() and w.controller.dirty and w.store.path==path
    assert w.save() and not w.controller.dirty and w.store.path==new
    assert path.read_bytes()==raw and storage.Store().open(new)['orders'][0]['name']=='unsaved'
