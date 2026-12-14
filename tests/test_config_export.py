from copy import deepcopy
from datetime import date, datetime, time
import math
import tomllib
import pytest
from PySide6.QtWidgets import QFileDialog
from app.models.document import blank, uid, DocumentError
from app.services.config import Config
from app.services.i18n import set_language
from app.storage.config_export import render_config, write_config
from app.storage.toml_store import Store
from app.views.main_window import MainWindow


def example():
    data = blank()
    root,child = uid(),uid()
    data['orders'] = [dict(id=child,parent_id=root,name='tls',expanded=False),
                      dict(id=root,name='server',expanded=False,color='#123456')]
    data['text_blocks'] = [dict(id=uid(),order_id=root,name=key,content=value,expanded=False)
                          for key,value in [('host','localhost'),('port','8080'),('enabled','true')]]
    data['text_blocks'].append(dict(id=uid(),order_id=child,name='证书.路径',content='C:\\证书\\x.pem',expanded=False))
    data['notes'] = [dict(id=uid(),name='提醒',content='保留 😀\n\n尾部  \n',expanded=False)]
    return data


@pytest.mark.parametrize('source,expected',[
    ('8080',8080),('3.14',3.14),('true',True),('false',False),
    ('0xFF',255),('[1, 2, 3]',[1,2,3]),('{ host = "localhost", port = 8080 }',{'host':'localhost','port':8080}),
    ('2026-12-10',date(2026,12,10)),('12:30:00',time(12,30)),
    ('2026-12-10T12:30:00',datetime(2026,12,10,12,30)),
    ('"8080"','8080'),("'''两行\n文字'''",'两行\n文字'),('00123','00123'),('True','True'),
    ('普通文字','普通文字'),('',''),('  文字\t\n\n','  文字\t\n\n'),
    ('1\ninjected = 2','1\ninjected = 2'),('1\n[other]\nx = 2','1\n[other]\nx = 2'),
    ('[1, invalid]','[1, invalid]'),('[1,2]\n# comment\nother=3','[1,2]\n# comment\nother=3'),
])
def test_types_and_lossless_string_fallback(source,expected):
    data=example();data['text_blocks'][0]['content']=source
    value=tomllib.loads(render_config(data))['server']['host']
    assert value==expected and type(value) is type(expected)


def test_hierarchy_literal_names_notes_and_source_unchanged():
    data=example();before=deepcopy(data);result=render_config(data)
    parsed=tomllib.loads(result)
    assert parsed=={'server':{'host':'localhost','port':8080,'enabled':True,
        'tls':{'证书.路径':'C:\\证书\\x.pem'}},'notes':{'提醒':'保留 😀\n\n尾部  \n'}}
    assert data==before
    for unwanted in ['metadata','expanded','order_id','editor_height',data['orders'][0]['id'],'#123456']:
        assert unwanted not in result
    assert tomllib.loads(render_config(blank()))=={}
    for special in ['inf','-inf','nan']:
        data['text_blocks'][0]['content']=special
        value=tomllib.loads(render_config(data))['server']['host']
        assert math.isnan(value) if special=='nan' else math.isinf(value)


@pytest.mark.parametrize('collision',['keys','orders','child','notes','note_keys'])
def test_duplicate_keys_and_table_collisions_are_errors(collision):
    data=example()
    if collision=='keys':data['text_blocks'][1]['name']='host'
    if collision=='orders':data['orders'].append(dict(id=uid(),name='server',expanded=True))
    if collision=='child':data['text_blocks'][0]['name']='tls'
    if collision=='notes':data['orders'][1]['name']='notes'
    if collision=='note_keys':data['notes'].append(dict(id=uid(),name='提醒',content='2',expanded=True))
    before=deepcopy(data)
    with pytest.raises(DocumentError,match='冲突'):render_config(data)
    assert data==before


@pytest.mark.parametrize('stage',['fsync','replace'])
def test_atomic_failure_keeps_existing_export(tmp_path,monkeypatch,stage):
    import app.storage.config_export as module
    path=tmp_path/'配置.toml';path.write_bytes(b'original')
    def fail(*args):raise OSError('disk failure')
    monkeypatch.setattr(module.os,stage,fail)
    with pytest.raises(OSError):write_config(path,render_config(example()))
    assert path.read_bytes()==b'original' and list(tmp_path.iterdir())==[path]


@pytest.fixture
def window(qtbot,tmp_path):
    config=Config(tmp_path/'cfg');config.values['language']='zh_CN'
    w=MainWindow(config,False)
    def clean(obj):
        for session in obj.sessions:session.controller.saved=deepcopy(session.controller.data)
    qtbot.addWidget(w,before_close_func=clean);w.show();qtbot.wait(20)
    yield w
    clean(w);w.close();set_language('zh_CN')


def test_ui_export_does_not_change_saved_project_or_layout(window,tmp_path,monkeypatch):
    w=window;source=tmp_path/'源.ofd';w.store.save(example(),source);w.controller.load(w.store.open(source))
    before=deepcopy(w.controller.data);raw=source.read_bytes();history=w.controller.history.index
    widths=w.splitter.sizes();tabs=w.tabs.count();selected=w.controller.selected
    path=tmp_path/'配置.TOML';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert w.export_config()
    assert tomllib.loads(path.read_text(encoding='utf-8'))['server']['port']==8080
    assert {x.name for x in tmp_path.iterdir() if x.is_file()}=={source.name,path.name}
    assert source.read_bytes()==raw and w.controller.data==before and not w.controller.dirty
    assert w.store.path==source and w.controller.history.index==history
    assert w.splitter.sizes()==widths and w.tabs.count()==tabs and w.controller.selected==selected
    assert any(a.text()=='导出 TOML 配置…' for a in w.file_menu.actions())
    w.switch_language('en',persist=False)
    assert any(a.text()=='Export TOML Configuration…' for a in w.file_menu.actions())


def test_ui_export_unsaved_current_tab_cancel_error_and_source_protection(window,tmp_path,monkeypatch):
    w=window;source=tmp_path/'源.ofd';Store().save(example(),source);w.open_path(source);raw=source.read_bytes()
    w.new();w.controller.load(example());w.controller.update('text_blocks',w.controller.data['text_blocks'][1]['id'],'content','9090')
    original=deepcopy(w.controller.data);history=w.controller.history.index;errors=[]
    monkeypatch.setattr(w,'error',errors.append)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:('',''))
    assert not w.export_config()
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(source),''))
    assert not w.export_config() and errors and source.read_bytes()==raw
    path=tmp_path/'导出';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert w.export_config()
    assert tomllib.loads(path.with_suffix('.toml').read_text(encoding='utf-8'))['server']['port']==9090
    path=tmp_path/'missing'/'bad.toml';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert not w.export_config() and len(errors)==2
    assert w.controller.data==original and w.controller.dirty and w.controller.history.index==history
    assert w.store.path is None


def test_conflict_leaves_destination_untouched(window,tmp_path,monkeypatch):
    w=window;data=example();data['text_blocks'][1]['name']='host';w.controller.load(data)
    path=tmp_path/'config.toml';path.write_bytes(b'keep this');messages=[]
    monkeypatch.setattr(w,'error',messages.append)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    w.switch_language('en',persist=False)
    assert not w.export_config() and path.read_bytes()==b'keep this'
    assert 'Conflicting configuration key or table name' in messages[0]
