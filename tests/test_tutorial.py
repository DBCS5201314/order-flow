import time
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import pytest
from PySide6.QtWidgets import QFileDialog,QMessageBox
from app.models.document import blank,validate,uid
from app.services.config import Config
from app.services.i18n import set_language
from app.services.tutorials import load_tutorial,tutorial_path
from app.storage.toml_store import Store,read,serialize,parse
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog


@pytest.fixture
def factory(qtbot,tmp_path):
    windows=[]
    def create(config_root=None,language='zh_CN',path=None,recover=False):
        config=Config(config_root or tmp_path/f'cfg-{len(windows)}')
        if language:config.values['language']=language
        window=MainWindow(config,recover=recover,startup_path=path)
        qtbot.addWidget(window,before_close_func=lambda w:[setattr(session.controller,'saved',deepcopy(session.controller.data)) for session in w.sessions])
        windows.append(window)
        window.show(); qtbot.wait(10)
        return window
    yield create
    for window in windows:
        for session in window.sessions:
            session.controller.saved=deepcopy(session.controller.data)
        window.close()
    set_language('zh_CN')


@pytest.mark.parametrize('language,first_name',[('zh_CN','01 欢迎使用'),('en','01 Welcome')])
def test_bundled_tutorial_is_valid_rich_plaintext_and_roundtrips(language,first_name):
    data,_=read(tutorial_path(language))
    validate(data)
    assert data['orders'][0]['name']==first_name
    assert len([o for o in data['orders'] if 'parent_id' not in o])==7
    assert any(o.get('parent_id') for o in data['orders'])
    assert len(data['text_blocks'])>=15 and len(data['notes'])==3
    assert any(not text['expanded'] for text in data['text_blocks'])
    body='\n'.join(text['content'] for text in data['text_blocks'])
    assert '**' in body and '<b>' in body and '\t' in body and '😀' in body
    assert 'Ctrl+S' in body and 'F1' in body
    assert parse(serialize(data))[0]==data


def test_working_copies_have_distinct_document_ids_and_never_mutate_resource():
    resource=tutorial_path('zh_CN'); before=resource.read_bytes()
    first=load_tutorial('zh_CN'); second=load_tutorial('zh_CN')
    assert first['metadata']['document_id']!=second['metadata']['document_id']
    first['notes'][0]['content']='修改练习'
    assert second['notes'][0]['content']!='修改练习'
    assert resource.read_bytes()==before


@pytest.mark.parametrize('language',['en','zh_CN'])
def test_tutorials_use_auto_height_in_resources_and_generator(language):
    from scripts.generate_tutorials import make_tutorial
    resource,_=read(tutorial_path(language))
    assert resource==make_tutorial(language)
    assert all('editor_height' not in item for group in ['text_blocks','notes'] for item in resource[group])


def test_first_default_startup_opens_tutorial_once_and_f1_remains_available(factory,qtbot):
    w=factory(language=None)
    assert not w.config.get('tutorial_seen')
    assert w.startup()
    qtbot.wait(30)
    assert w.tutorial_document and w.store.path is None
    assert not w.controller.dirty and w.controller.selected==w.controller.data['orders'][0]['id']
    assert w.config.get('language')=='en' and w.file_menu.title()=='File'
    assert w.controller.data['orders'][0]['name']=='01 Welcome'
    assert 'Tutorial' in w.windowTitle()
    assert w.config.get('tutorial_seen') and Config(w.config.root).get('tutorial_seen')
    assert w.panes['text_blocks'].cards and len(w.panes['notes'].cards)==3
    first_id=w.controller.data['metadata']['document_id']
    w.startup()
    assert w.controller.data['metadata']['document_id']==first_id
    again=factory(config_root=w.config.root,language=None)
    again.startup()
    assert not again.controller.data['orders'] and not again.tutorial_document
    tutorial_action=next(a for a in again.file_menu.actions() if a.text()=='Open Tutorial')
    assert tutorial_action.shortcut().toString()=='F1'
    tutorial_action.trigger(); qtbot.wait(30)
    assert again.tutorial_document and again.controller.data['metadata']['document_id']!=first_id


def test_automatic_startup_timer_uses_english_tutorial(factory,qtbot):
    w=factory(language=None,recover=True)
    qtbot.waitUntil(lambda:w.config.get('tutorial_seen'),timeout=3000)
    assert w.tutorial_document and w.controller.data['orders'][0]['name']=='01 Welcome'
    assert 'Tutorial' in w.windowTitle() and w.file_menu.title()=='File'


def test_explicit_file_wins_over_first_run_tutorial(factory,tmp_path):
    path=tmp_path/'用户文件.ofd'; data=blank()
    data['notes']=[dict(id=uid(),name='个人便签',content='保留用户内容',expanded=True)]
    Store().save(data,path)
    w=factory(path=path)
    assert w.startup()
    assert w.store.path==path and not w.tutorial_document
    assert w.controller.data['notes'][0]['content']=='保留用户内容'
    assert not w.config.get('tutorial_seen')


def test_recovery_decision_wins_even_if_first_run_tutorial_not_seen(factory,monkeypatch):
    w=factory()
    w.safety.write_recovery(blank(),w.store)
    calls=[]
    monkeypatch.setattr(w,'offer_recovery',lambda:calls.append('recovery'))
    monkeypatch.setattr(w,'open_tutorial',lambda:calls.append('tutorial'))
    w.startup()
    assert calls==['recovery']
    assert not w.config.get('tutorial_seen')


def test_open_tutorial_cancel_keeps_unsaved_work(factory,monkeypatch):
    w=factory(); note=w.controller.add('notes',name='自己的内容')
    w.controller.update('notes',note,'content','不能被教程替换')
    before=deepcopy(w.controller.data)
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.Cancel)
    original=w.session
    assert w.open_tutorial()
    assert original.controller.data['notes']==before['notes'] and original.controller.dirty
    assert len(w.sessions)==2 and w.tutorial_document and w.config.get('tutorial_seen')


def test_tutorial_ctrl_s_saves_new_user_copy_and_preserves_both_originals(factory,tmp_path,monkeypatch):
    w=factory(); originals={language:tutorial_path(language).read_bytes() for language in ('zh_CN','en')}
    assert w.open_tutorial()
    before_id=w.controller.data['metadata']['document_id']
    note=w.controller.data['notes'][0]['id']
    w.controller.update('notes',note,'content','我完成了练习')
    path=tmp_path/'我的教程练习.ofd'; captions=[]
    def choose(*args,**kwargs):captions.append(args[1]); return str(path),'Order Flow'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',choose)
    assert w.save()
    assert captions==['另存为']
    assert w.store.path==path and not w.tutorial_document and w.document_label is None
    assert read(path)[0]['notes'][0]['content']=='我完成了练习'
    assert w.controller.data['metadata']['document_id']!=before_id and not w.controller.dirty
    for language,before in originals.items():assert tutorial_path(language).read_bytes()==before
    assert w.config.get('recent')==[str(path)]


def test_saving_to_bundled_tutorial_is_refused(factory,monkeypatch):
    w=factory(); assert w.open_tutorial()
    path=tutorial_path('zh_CN'); before=path.read_bytes(); messages=[]
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(path),'Order Flow'))
    monkeypatch.setattr(w,'error',messages.append)
    assert not w.save()
    assert messages and path.read_bytes()==before and w.store.path is None and w.tutorial_document


def test_opening_bundled_path_is_protected_but_external_copy_is_user_owned(factory,tmp_path):
    w=factory(); resource=tutorial_path('en')
    assert w.open_path(resource)
    assert w.tutorial_document and w.store.path is None and w.controller.data['orders'][0]['name']=='01 Welcome'
    own=tmp_path/'tutorial.en.ofd'; own.write_bytes(resource.read_bytes())
    assert w.open_path(own)
    assert w.store.path==own and not w.tutorial_document


def test_unsaved_tutorial_uses_recovery_not_formal_autosave(factory,monkeypatch):
    w=factory(); assert w.open_tutorial()
    resource=tutorial_path('zh_CN'); before=resource.read_bytes()
    note=w.controller.data['notes'][0]['id']
    w.controller.update('notes',note,'content','未保存的练习')
    w.config.values.update(autosave=True,recovery=True)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:pytest.fail('No formal auto-save dialog for tutorial'))
    w.last_autosave=time.monotonic()-w.config.get('autosave_minutes')*60-1; w.last_recovery=time.monotonic()-w.config.get('recovery_seconds')-1; w.tick()
    recovery=w.safety.candidates()
    assert len(recovery)==1 and resource.read_bytes()==before and w.store.path is None
    restored,_,payload=w.safety.read_recovery(recovery[0])
    assert restored['notes'][0]['content']=='未保存的练习' and payload['path'] is None


def test_missing_tutorial_does_not_mark_seen_or_replace_work(factory,monkeypatch):
    import app.views.main_window as view
    w=factory(); messages=[]
    def fail(language):raise FileNotFoundError('tutorial missing')
    monkeypatch.setattr(view,'load_tutorial',fail)
    monkeypatch.setattr(w,'error',messages.append)
    assert not w.open_tutorial()
    assert messages and not w.controller.data['orders'] and not w.config.get('tutorial_seen')


def test_reset_all_preserves_tutorial_once_only_state(factory,qtbot):
    w=factory(); assert w.open_tutorial()
    dialog=SettingsDialog(w); qtbot.addWidget(dialog)
    dialog.reset_all()
    assert w.config.get('tutorial_seen')
    dialog.reject()


def test_reopen_starts_at_welcome_and_resets_practice_cursor(factory,qtbot):
    from PySide6.QtGui import QTextCursor
    w=factory(); assert w.open_tutorial(); qtbot.wait(30)
    first=w.controller.data['text_blocks'][0]['id']
    w.panes['text_blocks'].cards[first].editor.moveCursor(QTextCursor.End)
    assert w.panes['text_blocks'].cards[first].editor.textCursor().position()>0
    assert w.open_tutorial(); qtbot.wait(30)
    assert w.panes['text_blocks'].cards[first].editor.textCursor().position()==0
    assert w.panes['text_blocks'].scroll.verticalScrollBar().value()==0
    assert w.controller.selected==w.controller.data['orders'][0]['id'] and not w.controller.dirty


def test_pending_recovery_precedes_even_an_explicit_startup_file(factory,tmp_path,monkeypatch):
    w=factory(path=tmp_path/'saved.ofd')
    w.safety.write_recovery(blank(),w.store)
    calls=[]
    monkeypatch.setattr(w,'offer_recovery',lambda:calls.append('recovery') or True)
    monkeypatch.setattr(w,'open_path',lambda path:calls.append('file'))
    assert w.startup()
    assert calls==['recovery']


def test_opening_a_file_with_deferred_recovery_does_not_silently_discard_it(factory,tmp_path,monkeypatch):
    w=factory(); path=tmp_path/'saved.ofd'
    data=Store().save(blank(),path)
    recovered=deepcopy(data)
    recovered['notes']=[dict(id=uid(),name='未保存便签',content='待恢复内容',expanded=True)]
    source=Store(); source.open(path)
    recovery=w.safety.write_recovery(recovered,source)
    before=recovery.read_bytes(); calls=[]
    monkeypatch.setattr(w,'offer_recovery',lambda paths:calls.extend(paths) or False)
    assert not w.open_path(path)
    assert calls==[recovery] and recovery.read_bytes()==before
    assert w.store.path is None and not w.controller.data['notes']
    def discard(paths):
        for record in paths:record.unlink()
        return False
    monkeypatch.setattr(w,'offer_recovery',discard)
    assert w.open_path(path) and w.store.path==path
