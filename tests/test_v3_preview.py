from pathlib import Path
from copy import deepcopy
import pytest
import tomlkit
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QDialog,QFileDialog
from app.models.document import DocumentError
from app.controllers.document import Controller
from app.services.config import Config
from app.storage.structured import parse_md,render_profile,grid_rows,grid_text
from app.storage.toml_store import Store
from app.storage.config_export import render_config
from app.views.local_tools import Versions,Grid,edit_grid,import_md,copy_prompt
from app.views.main_window import MainWindow

SAMPLE=Path(__file__).resolve().parents[1]/'examples/OrderFlow3.md'


def sample():
    return parse_md(SAMPLE.read_text(encoding='utf-8'))


def test_profile(tmp_path):
    d=sample()
    assert d['orders'][0]['color']=='#8DCBFF'
    assert d['text_blocks'][1]['of_table']
    assert d['text_blocks'][2]['color']=='#C5B4FF'
    assert d['orders'][1]['parent_id']==d['orders'][0]['id']
    assert len(d['notes'])==2
    md=render_profile(d)
    assert render_profile(parse_md(md))==md
    path=tmp_path/'雾港.ofd'
    Store().save(d,path)
    assert render_profile(Store().open(path))==md
    out=tomlkit.parse(render_config(d)).unwrap()
    assert out['第一章 · 潮汐']['场景时间表'][1]['线索']=='三声钟响'


def test_grid_escape():
    rows=[['X','Y'],['a|b','001'],[r'c:\new','a\nb']]
    assert grid_rows(grid_text(rows))==rows


@pytest.mark.parametrize('source',['## Title','# Title\n### Skip','# A\n## B\n**C**\n| a | b |\n| --- | --- |\n| c |'])
def test_invalid_profile(source):
    with pytest.raises(DocumentError):parse_md(source)


def test_clone_and_undo():
    c=Controller()
    c.load(sample())
    before=deepcopy(c.data)
    original=c.selected
    new=c.duplicate()
    assert c.data['orders'][1]['id']==new
    assert c.item('orders',new)['name']=='第一章 · 潮汐1'
    assert len(c.descendants(new))==1
    assert len([b for b in c.data['text_blocks'] if b['order_id']==new and b.get('of_table')])==1
    c.undo()
    assert c.data==before
    c.undo(True)
    c.duplicate(original)
    assert c.item('orders',c.selected)['name'].endswith('2')


@pytest.fixture
def win(tmp_path,qtbot):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    qtbot.addWidget(w,before_close_func=lambda obj:[setattr(s.controller,'saved',deepcopy(s.controller.data)) for s in obj.sessions])
    w.resize(1100,720)
    w.show()
    w.controller.load(w.store.save(sample(),tmp_path/'demo.ofd'))
    qtbot.wait(50)
    yield w
    for s in w.sessions:s.controller.saved=deepcopy(s.controller.data)


def test_versions_and_hotkey(win,qtbot):
    w=win
    assert w.version_button.x()>w.network_button.x()
    assert w.version_button.text()=='Versions'
    w.switch_language('zh_CN')
    assert w.version_button.text()=='版本'
    v=Versions(w)
    v.note.setText('初稿')
    v.save_version()
    assert v.history.count()==1
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    qtbot.keyClick(w,Qt.Key_D,modifier=Qt.ControlModifier)
    qtbot.wait(30)
    assert len(w.controller.data['orders'])==5
    old=w.controller
    v.restore_version()
    assert old is not w.controller and old.dirty
    assert len(w.controller.data['orders'])==3
    assert not w.store.path and w.controller.dirty


def test_import_and_edit(win,qtbot,monkeypatch):
    w=win
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**kw:(str(SAMPLE),''))
    import_md(w)
    qtbot.wait(40)
    assert w.controller.dirty and not w.store.path
    ident=w.controller.data['text_blocks'][1]['id']
    card=w.panes['text_blocks'].cards[ident]
    assert card.grid.item(1,1).text()=='渡口'
    def edit(d):
        g=d.findChild(Grid)
        g.setCurrentCell(1,0)
        QApplication.clipboard().setText('00:00\t灯塔\t大雾')
        qtbot.keyClick(g,Qt.Key_V,modifier=Qt.ControlModifier)
        return 1
    monkeypatch.setattr(QDialog,'exec',edit)
    edit_grid(w,ident)
    assert '灯塔' in w.controller.item('text_blocks',ident)['content']
    w.controller.undo()
    assert '渡口' in w.controller.item('text_blocks',ident)['content']
    copy_prompt(w)
    assert '<!-- blue -->' in QApplication.clipboard().text()
