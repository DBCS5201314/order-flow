from copy import deepcopy
import tomllib
import pytest
from PySide6.QtCore import Qt,QMimeData
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication,QMessageBox,QLabel
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog
from app.services.config import Config
from app.views.card_clipboard import MIME,external
from app.controllers.fragments import ORDERS,TEXT,NOTES
from app.models.document import DocumentError,validate
from app.storage.structured import grid_rows,grid_text


@pytest.fixture
def w(qtbot,tmp_path):
    win=MainWindow(Config(tmp_path/'prefs'),False)
    win.config.values['close_to_tray']=False
    def clean(obj):
        for session in obj.sessions:session.controller.saved=deepcopy(session.controller.data)
    qtbot.addWidget(win,before_close_func=clean)
    win.show()
    win.activateWindow()
    qtbot.wait(25)
    yield win
    QApplication.clipboard().clear()


def tree(w):
    c=w.controller
    a=c.add(ORDERS,name='Root')
    b=c.add(ORDERS,a,name='Child')
    t=c.add(TEXT,b,name='key')
    c.update(TEXT,t,'content','123')
    c.update(TEXT,t,'color','#FFE189')
    c.update(TEXT,t,'editor_height',120)
    w.clips.choose(ORDERS,a)
    return a,b,t


def test_keyboard_tree_roundtrip_and_independent_repeat(w,qtbot):
    a,b,t=tree(w)
    qtbot.waitUntil(lambda:a in w.panes[ORDERS].cards)
    qtbot.mouseClick(w.panes[ORDERS].cards[a].label,Qt.LeftButton)
    qtbot.keyClick(QApplication.focusWidget(),Qt.Key_C,Qt.ControlModifier)
    mime=QApplication.clipboard().mimeData()
    assert mime.hasFormat(MIME) and a not in bytes(mime.data(MIME)).decode()
    assert len(external(mime,ORDERS)[ORDERS])==2
    w.new()
    qtbot.keyClick(w,Qt.Key_V,Qt.ControlModifier)
    c=w.controller
    root,child=c.data[ORDERS]
    text,=c.data[TEXT]
    assert child['parent_id']==root['id'] and text['order_id']==child['id']
    assert text['id']!=t and text['color']=='#FFE189' and text['editor_height']==120
    qtbot.keyClick(w,Qt.Key_V,Qt.ControlModifier|Qt.ShiftModifier)
    assert len(c.data[ORDERS])==4 and len(c.data[TEXT])==2
    assert c.data[ORDERS][2]['parent_id']==root['id']
    validate(c.data)
    c.undo()
    assert len(c.data[ORDERS])==2 and len(w.sessions[0].controller.data[ORDERS])==2


def test_cut_pair_and_intervening_edit(w):
    a,b,t=tree(w)
    old=w.controller
    w.clips.copy('cut')
    assert old.item(TEXT,t)
    w.new()
    assert w.clips.paste()
    c=w.controller
    assert not old.data[ORDERS] and len(c.data[ORDERS])==2
    n=c.add(NOTES)
    old.undo()
    assert not old.data[ORDERS] and c.item(NOTES,n)
    c.undo()
    c.undo()
    assert old.item(TEXT,t) and not c.data[ORDERS]
    old.undo(True)
    assert not old.data[ORDERS] and c.data[TEXT]


def test_cut_esc_cycle_and_modified_source(w,qtbot):
    a,b,t=tree(w)
    w.clips.copy('cut')
    with pytest.raises(DocumentError):w.clips.paste(True,(ORDERS,b))
    qtbot.keyClick(w,Qt.Key_Escape)
    assert not w.clips.cutting
    w.clips.copy('cut')
    w.controller.update(TEXT,t,'content','changed')
    w.new()
    with pytest.raises(DocumentError):w.clips.paste()
    assert not w.controller.data[ORDERS] and w.sessions[0].controller.item(TEXT,t)['content']=='changed'


def test_same_document_move_and_undo(w):
    a,b,t=tree(w)
    sibling=w.controller.add(ORDERS)
    w.clips.choose(ORDERS,b)
    w.clips.copy('cut')
    assert w.clips.paste(True,(ORDERS,sibling))
    assert w.controller.item(ORDERS,b)['parent_id']==sibling
    w.controller.undo()
    assert w.controller.item(ORDERS,b)['parent_id']==a


def test_multi_selection_deletes_one_undo_step(w,qtbot,monkeypatch):
    a,b,t=tree(w)
    last=w.controller.add(ORDERS)
    qtbot.waitUntil(lambda:last in w.panes[ORDERS].cards)
    def click(i,m=Qt.NoModifier):
        qtbot.mouseClick(w.panes[ORDERS].cards[i].label,Qt.LeftButton,m)
    click(a)
    click(b,Qt.ControlModifier)
    w.clips.copy()
    assert len(w.clips.part[ORDERS])==2
    click(a)
    click(last,Qt.ShiftModifier)
    assert w.session.marked=={a,b,last}
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.Yes)
    w.delete_selected()
    assert not w.controller.data[ORDERS] and not w.controller.data[TEXT]
    w.controller.undo()
    assert w.controller.item(TEXT,t) and w.controller.item(ORDERS,last)


def test_template_and_outline(w):
    a,b,t=tree(w)
    table=w.controller.add(TEXT,a)
    w.controller.item(TEXT,table).update(of_table=True,content=grid_text([['H'],['secret']]))
    w.clips.copy('template')
    text,grid=w.clips.part[TEXT]
    assert text['content']=='' and grid_rows(grid['content'])==[['H'],['']]
    w.clips.copy('outline')
    assert not w.clips.part[TEXT] and len(w.clips.part[ORDERS])==2


@pytest.mark.parametrize('mode',['md','toml','plain','names'])
def test_copy_as(w,mode):
    tree(w)
    assert w.clips.copy(mode)
    body=QApplication.clipboard().text()
    if mode=='names':assert body=='Root'
    else:assert '123' in body
    if mode=='toml':assert tomllib.loads(body)['Root']['Child']['key']==123
    if mode=='md':assert '**key**' in body


def test_editor_shortcuts_and_conversion(w,qtbot):
    a,b,t=tree(w)
    w.clips.choose(ORDERS,b)
    qtbot.waitUntil(lambda:t in w.panes[TEXT].cards)
    e=w.panes[TEXT].cards[t].editor
    e.setFocus()
    e.selectAll()
    qtbot.keyClick(e,Qt.Key_C,Qt.ControlModifier)
    assert QApplication.clipboard().text()=='123' and not w.clips.part
    w.clips.choose(TEXT,t)
    w.clips.copy()
    assert w.clips.paste(target=(NOTES,None))
    assert w.controller.data[NOTES][0]['content']=='123'


def test_external_text_image_and_grid(w):
    clip=QApplication.clipboard()
    clip.setText('a\tb\n1\t2')
    assert w.clips.paste()
    assert grid_rows(w.controller.data[TEXT][0]['content'])==[['a','b'],['1','2']]
    img=QImage(3,3,QImage.Format_RGB32)
    img.fill(Qt.red)
    clip.setImage(img)
    assert w.clips.paste()
    assert w.controller.data[TEXT][-1]['of_image']
    w.clips.choose(ORDERS,w.controller.selected)
    w.clips.copy()
    assert external(clip.mimeData(),ORDERS)[TEXT][-1]['of_image']
    clip.setText('plain')
    assert w.clips.paste(target=(NOTES,None))
    assert w.controller.data[NOTES][0]['content']=='plain'


def test_malformed_payload_preserves_project(w):
    tree(w)
    mime=QMimeData()
    mime.setData(MIME,b'{"notes":[]}')
    QApplication.clipboard().setMimeData(mime)
    before=deepcopy(w.controller.data)
    with pytest.raises(DocumentError):w.clips.paste()
    assert before==w.controller.data


def test_encrypted_copy_and_decline(w,monkeypatch):
    tree(w)
    w.store.set_password('test-password')
    clip=QApplication.clipboard()
    clip.setText('sentinel')
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.No)
    assert not w.clips.copy('md')
    w.clips.copy()
    assert clip.text()=='sentinel'
    w.new()
    assert not w.clips.paste() and not w.controller.data[ORDERS]
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.Yes)
    assert w.clips.paste()


def test_about_link_both_languages(w,qtbot):
    d=SettingsDialog(w)
    qtbot.addWidget(d)
    for lang in ['en','zh_CN']:
        d.live('language',lang)
        link=d.findChild(QLabel,'projectRepository')
        assert link.openExternalLinks() and 'href="https://github.com/DBCS5201314/order-flow"' in link.text()
