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


@pytest.mark.parametrize('size,saving',[(12,False),(20,True)])
def test_file_header_has_vertical_space_for_font(window,qtbot,tmp_path,size,saving):
    from PySide6.QtWidgets import QTreeView
    dialog=QFileDialog(window)
    qtbot.addWidget(dialog)
    dialog.setOption(QFileDialog.DontUseNativeDialog)
    dialog.setAcceptMode(QFileDialog.AcceptSave if saving else QFileDialog.AcceptOpen)
    dialog.setDirectory(str(tmp_path))
    dialog.setViewMode(QFileDialog.Detail)
    window.config.values['ui_size']=size
    window.apply_theme(rebuild=False)
    controls=ui.PickerControls(window,saving)
    dialog.show()
    controls.attach(dialog)
    header=dialog.findChild(QTreeView,'treeView').header()
    qtbot.waitUntil(lambda:header.isVisible() and header.viewport().height()>=header.fontMetrics().height()+8)
    assert header.viewport().height()==header.height()
    label=header.model().headerData(0,Qt.Horizontal)
    assert header.sectionSize(0)>=header.fontMetrics().horizontalAdvance(label)+36
    dialog.reject()


@pytest.mark.parametrize('mode,name',[(QFileDialog.Detail,'treeView'),(QFileDialog.List,'listView')])
def test_inline_rename_fits_row_and_commits(window,qtbot,tmp_path,mode,name):
    path=tmp_path/'原名.ofd'
    path.write_bytes(b'example')
    window.config.values['ui_size']=16
    window.apply_theme(rebuild=False)
    dialog=QFileDialog(window)
    qtbot.addWidget(dialog)
    dialog.setOption(QFileDialog.DontUseNativeDialog)
    dialog.setDirectory(str(tmp_path))
    dialog.setViewMode(mode)
    controls=ui.PickerControls(window,False)
    dialog.show()
    controls.attach(dialog)
    view=dialog.findChild(QAbstractItemView,name)
    qtbot.waitUntil(lambda:view.model().index(str(path)).isValid())
    index=view.model().index(str(path))
    view.setCurrentIndex(index)
    view.edit(index)
    qtbot.waitUntil(lambda:any(e.isVisible() for e in view.findChildren(QLineEdit)))
    editor=next(e for e in view.findChildren(QLineEdit) if e.isVisible())
    qtbot.waitUntil(lambda:editor.height()>=editor.sizeHint().height())
    assert editor.height()>=editor.fontMetrics().height()+6
    assert controls.editor.height()>=controls.editor.sizeHint().height()
    editor.setText('新名称.ofd')
    qtbot.keyClick(editor,Qt.Key_Return)
    new=tmp_path/'新名称.ofd'
    qtbot.waitUntil(new.exists)
    assert new.read_bytes()==b'example' and not path.exists()
    dialog.reject()


@pytest.mark.parametrize('case',['confirm','cancel','open','changed','unsupported'])
def test_folder_trash_requires_confirmation_and_protects_open_descendants(window,tmp_path,monkeypatch,case):
    folder=tmp_path/'项目文件夹'
    nested=folder/'nested'
    nested.mkdir(parents=True)
    extra=nested/'other.txt'
    extra.write_bytes(b'content')
    if case=='open':
        window.store.path=nested/'editing.ofd'
    moved=[]; prompts=[]; warnings=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:warnings.append(args))
    def answer(box):
        prompts.append(box.text())
        assert box.informativeText()==str(folder)
        assert box.buttonRole(box.defaultButton())==QMessageBox.RejectRole
        if case=='cancel':
            box.reject()
            return
        if case=='changed':
            folder.rename(tmp_path/'old')
            folder.mkdir()
        next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.DestructiveRole).click()
    monkeypatch.setattr(QMessageBox,'exec',answer)
    class FakeFile:
        def __init__(self,path):self.path=Path(path)
        @staticmethod
        def supportsMoveToTrash():return case!='unsupported'
        def moveToTrash(self):
            moved.append(self.path)
            self.path.rename(tmp_path/'trash')
            return True
    monkeypatch.setattr(ui,'QFile',FakeFile)
    assert ui.trash_project(window,window,folder)==(case=='confirm')
    assert bool(prompts)==(case not in ['open','unsupported'])
    assert bool(warnings)==(case in ['open','unsupported','changed'])
    assert moved==([folder] if case=='confirm' else [])
    expected={'confirm':'trash','changed':'old'}.get(case,folder.name)
    assert (tmp_path/expected/'nested'/'other.txt').read_bytes()==b'content'


@pytest.mark.parametrize('mode',[QFileDialog.List,QFileDialog.Detail])
@pytest.mark.parametrize('saving',[True,False])
def test_picker_focus_clears_stale_targets(window,qtbot,tmp_path,monkeypatch,mode,saving):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication
    folder=tmp_path/'source'
    folder.mkdir()
    target=folder/'example.ofd'
    target.touch()
    sub=tmp_path/'sub'
    sub.mkdir()
    dialog=QFileDialog(window)
    qtbot.addWidget(dialog)
    dialog.setOption(QFileDialog.DontUseNativeDialog)
    dialog.setAcceptMode(QFileDialog.AcceptSave if saving else QFileDialog.AcceptOpen)
    dialog.setFileMode(QFileDialog.AnyFile if saving else QFileDialog.ExistingFile)
    dialog.setDirectory(str(folder))
    dialog.setViewMode(mode)
    controls=ui.PickerControls(window,saving)
    app=QApplication.instance()
    calls=[]
    monkeypatch.setattr(ui,'trash_project',lambda *args:calls.append(args) or False)
    app.installEventFilter(controls)
    try:
        dialog.show()
        dialog.activateWindow()
        qtbot.waitUntil(dialog.isActiveWindow)
        view=next(v for v in controls.views if v.isVisible())
        qtbot.waitUntil(lambda:view.model().index(str(target)).isValid())
        edit=controls.editor
        def click_file():
            index=view.model().index(str(target))
            qtbot.waitUntil(lambda:view.visualRect(index).isValid())
            qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=view.visualRect(index).center())
            assert controls.selected()==target and controls.trash.isEnabled()
        def cleared():
            assert not view.selectionModel().hasSelection()
            assert not view.currentIndex().isValid()
            assert not controls.trash.isEnabled() and controls.selected() is None
        edit.setFocus()
        edit.selectAll()
        qtbot.keyClicks(edit,'draft.ofd')
        click_file()
        blank=QPoint(15,view.viewport().height()-10)
        assert not view.indexAt(blank).isValid()
        qtbot.mouseClick(view.viewport(),Qt.LeftButton,pos=blank)
        cleared()
        assert edit.text()==('draft.ofd' if saving else '')
        qtbot.keyClick(view,Qt.Key_Delete)
        assert not calls
        click_file()
        qtbot.mouseClick(edit,Qt.LeftButton)
        cleared()
        assert edit.text()==target.name
        edit.selectAll()
        qtbot.keyClicks(edit,target.name)
        cleared()
        assert Path(dialog.selectedFiles()[0])==target
        edit.selectAll()
        controls.preview.setFocus()
        assert not edit.hasSelectedText()
        click_file()
        dialog.setDirectory(str(sub))
        cleared()
        assert not calls and target.exists()
    finally:
        app.removeEventFilter(controls)
        dialog.reject()
