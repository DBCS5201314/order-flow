from copy import deepcopy
import json
from pathlib import Path
import pytest
from PySide6.QtWidgets import QMessageBox,QFileDialog
from app.controllers.document import Controller
from app.models.document import blank
from app.services.config import Config
from app.storage.toml_store import Store,read
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog


@pytest.fixture
def factory(qtbot,tmp_path):
    windows=[]
    def clean(window):
        for session in window.sessions:session.controller.saved=deepcopy(session.controller.data)
    def create(config_root=None,startup_path=None):
        cfg=Config(config_root or tmp_path/'cfg')
        w=MainWindow(cfg,recover=False,startup_path=startup_path)
        qtbot.addWidget(w,before_close_func=clean);windows.append(w)
        w.show();qtbot.wait(15)
        return w
    yield create
    for window in windows:
        if window.isVisible():clean(window);window.close()


def document(path,label):
    c=Controller();a=c.add('orders',name=label);b=c.add('orders',name=label+' child')
    block=c.add('text_blocks',b);c.update('text_blocks',block,'content','private-body-'+label)
    Store().save(c.data,path)
    return a,b


def test_reopen_order_active_tab_selected_order_and_no_offline_time(factory,qtbot,tmp_path):
    a,b=tmp_path/'一.ofd',tmp_path/'two.ofd'
    _,selected=document(a,'one');document(b,'two')
    w=factory();w.open_path(a);w.controller.select(selected);w.open_path(b)
    w.tabs.setCurrentIndex(0);before=[read(s.store.path)[0]['metadata']['editing_seconds'] for s in w.sessions]
    assert w.close()
    cfg=Config(w.config.root)
    assert [entry['path'] for entry in cfg.get('last_tabs')]==[str(a),str(b)]
    assert cfg.get('last_active_tab')==0
    assert 'private-body' not in cfg.path.read_text(encoding='utf-8')
    again=factory();assert again.startup();qtbot.wait(25)
    assert [s.store.path for s in again.sessions]==[a,b] and again.store.path==a
    assert again.controller.selected==selected and not any(s.controller.dirty for s in again.sessions)
    assert [s.controller.data['metadata']['editing_seconds'] for s in again.sessions]==before


def test_closed_tabs_do_not_reappear(factory,tmp_path):
    a,b=tmp_path/'a.ofd',tmp_path/'b.ofd';document(a,'a');document(b,'b')
    w=factory();w.open_path(a);w.open_path(b);assert w.close_tab(0);assert w.close()
    again=factory();assert again.startup()
    assert len(again.sessions)==1 and again.store.path==b


def test_discard_saved_edits_reopens_disk_version(factory,tmp_path,monkeypatch):
    path=tmp_path/'saved.ofd';document(path,'saved')
    w=factory();w.open_path(path);item=w.controller.data['orders'][0]['id']
    w.controller.update('orders',item,'name','discarded')
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Discard)
    assert w.close();again=factory();assert again.startup()
    assert again.controller.item('orders',item)['name']=='saved' and not again.controller.dirty


def test_unsaved_discard_does_not_resurrect_content(factory,monkeypatch):
    w=factory();w.config.values['tutorial_seen']=True
    item=w.controller.add('notes',name='discard me');w.controller.update('notes',item,'content','secret')
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Discard)
    assert w.close();assert Config(w.config.root).get('last_tabs')==[]
    again=factory();again.startup();assert not again.controller.data['notes']


def test_cancel_exit_keeps_previous_manifest_and_live_tabs(factory,tmp_path,monkeypatch):
    previous=tmp_path/'old.ofd';document(previous,'old')
    w=factory();w.config.values['last_tabs']=[dict(kind='file',path=str(previous))];w.config.save()
    w.controller.add('notes');w.new();w.controller.add('notes');original=w.session
    decisions=iter([QMessageBox.Discard,QMessageBox.Cancel])
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:next(decisions))
    assert not w.close() and w.session is original and len(w.sessions)==2
    assert Config(w.config.root).get('last_tabs')==[dict(kind='file',path=str(previous))]


def test_save_as_during_exit_records_final_path(factory,tmp_path,monkeypatch):
    w=factory();w.controller.add('notes',name='saved on exit');path=tmp_path/'new.ofd'
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Save)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert w.close();again=factory();assert again.startup()
    assert again.store.path==path and again.controller.data['notes'][0]['name']=='saved on exit'


def test_failed_save_during_exit_does_not_replace_manifest(factory,tmp_path,monkeypatch):
    w=factory();w.config.values['last_tabs']=[dict(kind='blank')];w.config.save();w.controller.add('notes')
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Save)
    monkeypatch.setattr(w,'save',lambda:False)
    assert not w.close() and w.controller.dirty
    assert Config(w.config.root).get('last_tabs')==[dict(kind='blank')]


def test_settings_write_failure_blocks_exit_and_preserves_recovery(factory,monkeypatch):
    w=factory();w.controller.add('notes');record=w.safety.write_recovery(w.controller.data,w.store,w.session.recovery_key)
    original=deepcopy(w.config.get('last_tabs'));messages=[]
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Discard)
    monkeypatch.setattr(w,'error',messages.append)
    def fail():raise OSError('read only')
    monkeypatch.setattr(w.config,'save',fail)
    assert not w.close() and w.isVisible() and record.exists() and messages
    assert w.config.get('last_tabs')==original


def test_missing_invalid_files_are_skipped_and_reported(factory,tmp_path,monkeypatch):
    good=tmp_path/'good.ofd';document(good,'good');bad=tmp_path/'bad.ofd';bad.write_text('not toml',encoding='utf-8')
    missing=tmp_path/'missing.ofd';w=factory()
    w.config.values.update(last_tabs=[dict(kind='file',path=str(p)) for p in [missing,good,bad]],last_active_tab=2)
    monkeypatch.setattr(w,'error',lambda text:pytest.fail('Restoration should aggregate failures'))
    assert w.startup() and len(w.sessions)==1 and w.store.path==good
    assert 'missing.ofd' in w.statusBar().currentMessage() and 'bad.ofd' in w.statusBar().currentMessage()


def test_recovery_merges_saved_tabs_without_duplicate_or_overwrite(factory,tmp_path,monkeypatch):
    a,b=tmp_path/'a.ofd',tmp_path/'b.ofd';document(a,'a');document(b,'b')
    w=factory();w.config.values.update(last_tabs=[dict(kind='file',path=str(p)) for p in [a,b]],last_active_tab=1)
    source=Store();data=source.open(b);data['orders'][0]['name']='recovered';before=b.read_bytes()
    record=w.safety.write_recovery(data,source,'session-recovery')
    monkeypatch.setattr(QMessageBox,'exec',lambda self:0)
    monkeypatch.setattr(QMessageBox,'clickedButton',lambda self:next(button for button in self.buttons() if button.text()=='Recover Edits'))
    assert w.startup() and [s.store.path for s in w.sessions]==[a,b]
    assert w.store.path==b and w.controller.data['orders'][0]['name']=='recovered' and w.controller.dirty
    assert b.read_bytes()==before and record.exists()


def test_deferred_recovery_skips_only_its_file_and_keeps_record(factory,tmp_path,monkeypatch):
    a,b=tmp_path/'a.ofd',tmp_path/'b.ofd';document(a,'a');document(b,'b')
    w=factory();w.config.values['last_tabs']=[dict(kind='file',path=str(p)) for p in [a,b]]
    source=Store();data=source.open(a);record=w.safety.write_recovery(data,source,'session-pending');calls=[]
    monkeypatch.setattr(w,'offer_recovery',lambda:calls.append(1) or False)
    assert w.startup() and calls==[1] and len(w.sessions)==1 and w.store.path==b and record.exists()


def test_explicit_file_has_priority_over_previous_tabs(factory,tmp_path):
    a,b=tmp_path/'a.ofd',tmp_path/'b.ofd';document(a,'a');document(b,'b')
    w=factory(startup_path=b);w.config.values['last_tabs']=[dict(kind='file',path=str(a))]
    assert w.startup() and len(w.sessions)==1 and w.store.path==b


def test_reopen_setting_off_and_cancel_reset_preserve_workspace(factory,qtbot,tmp_path):
    path=tmp_path/'a.ofd';document(path,'a');w=factory()
    entries=[dict(kind='file',path=str(path))];w.config.values.update(last_tabs=entries,reopen_tabs=False,tutorial_seen=True)
    w.startup();assert w.store.path is None
    dialog=SettingsDialog(w);qtbot.addWidget(dialog)
    assert not dialog.controls['reopen_tabs'][1].isChecked()
    dialog.reset_all();assert w.config.get('last_tabs')==entries and w.config.get('reopen_tabs')
    dialog.reject();assert not w.config.get('reopen_tabs') and w.config.get('last_tabs')==entries


def test_tutorial_language_and_empty_tab_restore_in_original_order(factory,qtbot):
    w=factory();w.open_tutorial('zh_CN');w.new();assert len(w.sessions)==2;assert w.close()
    again=factory();assert again.startup();qtbot.wait(20)
    assert len(again.sessions)==2 and again.sessions[0].tutorial_document
    assert again.sessions[0].controller.data['orders'][0]['name']=='01 欢迎使用'
    assert again.session is again.sessions[1] and not any(again.controller.data[group] for group in again.panes)
    assert again.config.get('language')=='en'


def test_no_tabs_at_exit_does_not_reopen_placeholder_or_first_tutorial(factory,tmp_path):
    path=tmp_path/'a.ofd';document(path,'a');w=factory();w.config.values['tutorial_seen']=True
    w.open_path(path);w.close_document();assert not w.controller.active;assert w.close()
    again=factory();again.startup();assert again.config.get('last_tabs')==[] and again.store.path is None and not again.tutorial_document


def test_malformed_workspace_config_discards_unknown_content(tmp_path):
    root=tmp_path/'cfg';root.mkdir()
    (root/'settings.json').write_text(json.dumps(dict(last_tabs=[None,{},dict(kind='unknown'),dict(kind='file',path=9),
        dict(kind='tutorial',language='xx'),dict(kind='blank',body='private'),dict(kind='file',path='a.ofd',selected='bad')],
        last_active_tab=999)),encoding='utf-8')
    cfg=Config(root)
    assert cfg.get('last_tabs')==[dict(kind='blank'),dict(kind='file',path='a.ofd')]
    assert cfg.get('last_active_tab')==1
