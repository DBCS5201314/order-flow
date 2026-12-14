import time
from copy import deepcopy
import json
import pytest
from PySide6.QtCore import Qt, QMimeData, QEvent, QPoint
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
from app.services.config import Config
from app.services.timer import SessionClock
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog
from app.storage.toml_store import Store, read
from app.models.document import blank
from app.themes.palette import DARK
from app.widgets.card import MIME
from app.widgets.panes import payload


@pytest.fixture
def window(qtbot,tmp_path):
    config=Config(tmp_path/'settings'); config.values['language']='zh_CN'
    w=MainWindow(config,recover=False)
    def clean(obj):
        for session in obj.sessions:
            session.controller.saved=deepcopy(session.controller.data)
    qtbot.addWidget(w,before_close_func=clean)
    w.show(); w.activateWindow(); qtbot.wait(25)
    yield w
    clean(w); w.close()


def settle(qtbot):
    qtbot.wait(30)


def test_real_double_click_rename_enter_escape_and_switch_commit(window,qtbot):
    w=window; ident=w.controller.add('orders',name='原始名称'); settle(qtbot)
    card=w.panes['orders'].cards[ident]
    qtbot.mouseDClick(card.label,Qt.LeftButton); settle(qtbot)
    assert card.name_edit.isVisible() and card.name_edit.hasFocus()
    card.name_edit.setText('双击改名'); qtbot.keyClick(card.name_edit,Qt.Key_Return)
    assert w.controller.item('orders',ident)['name']=='双击改名'
    qtbot.mouseDClick(card.label,Qt.LeftButton)
    card.name_edit.setText('不提交'); qtbot.keyClick(card.name_edit,Qt.Key_Escape)
    assert w.controller.item('orders',ident)['name']=='双击改名'
    first=w.session
    qtbot.mouseDClick(card.label,Qt.LeftButton); card.name_edit.setText('切换时提交')
    w.new(); settle(qtbot)
    assert first.controller.item('orders',ident)['name']=='切换时提交'


def test_tabs_keep_history_selection_cursor_and_save_state(window,qtbot,tmp_path,monkeypatch):
    w=window; first=w.session; c=w.controller
    order=c.add('orders'); text=c.add('text_blocks',order); c.update('text_blocks',text,'content','abcdef')
    settle(qtbot)
    editor=w.panes['text_blocks'].cards[text].editor
    cursor=editor.textCursor(); cursor.setPosition(3); editor.setTextCursor(cursor)
    w.new(); second=w.session; other=w.controller.add('notes',name='第二文档'); settle(qtbot)
    assert len(w.sessions)==2 and second.controller is not c
    w.tabs.setCurrentIndex(0); settle(qtbot)
    assert w.controller is c and c.selected==order
    assert w.panes['text_blocks'].cards[text].editor.textCursor().position()==3
    w.undo_action.trigger(); settle(qtbot)
    assert c.item('text_blocks',text)['content']==''
    assert second.controller.item('notes',other)['name']=='第二文档'
    path=tmp_path/'first.ofd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert w.save() and not first.controller.dirty and second.controller.dirty
    assert '*' not in w.tabs.tabText(0) and '*' in w.tabs.tabText(1)


def test_open_duplicate_activates_existing_and_save_as_cannot_overwrite_open_file(window,qtbot,tmp_path,monkeypatch):
    w=window; paths=[tmp_path/'a.ofd',tmp_path/'b.ofd']
    for path in paths:Store().save(blank(),path)
    assert w.open_path(paths[0]); a=w.session
    assert w.open_path(paths[1]); assert len(w.sessions)==2
    assert w.open_path(paths[0].parent/'.'/paths[0].name) and w.session is a
    messages=[]; monkeypatch.setattr(w,'error',messages.append)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(paths[1]),''))
    before=paths[1].read_bytes()
    assert not w.save(True) and messages and paths[1].read_bytes()==before


def test_tab_clock_pauses_background_and_preserves_fraction(window,qtbot,monkeypatch):
    w=window; now=[0.0]; first=w.session
    first.clock=SessionClock(lambda:now[0]); monkeypatch.setattr(w,'isActiveWindow',lambda:True)
    first.controller.add('notes'); w.record_time(True)
    now[0]=2.4; w.new(); second=w.session; second.controller.add('notes')
    second.clock=SessionClock(lambda:now[0]); w.record_time(True)
    assert first.controller.data['metadata']['editing_seconds']==2
    now[0]=12.9; w.tabs.setCurrentIndex(0)
    assert second.controller.data['metadata']['editing_seconds']==10
    now[0]=13.6; w.record_time(True)
    assert first.controller.data['metadata']['editing_seconds']==3
    w.record_time(False); now[0]=100; w.record_time(True)
    assert first.controller.data['metadata']['editing_seconds']==3
    assert second.controller.data['metadata']['editing_seconds']==10


def test_closing_background_tab_cancel_failed_save_and_discard(window,qtbot,monkeypatch):
    w=window; w.controller.add('notes'); first=w.session; w.new(); second=w.session
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Cancel)
    assert not w.close_tab(0) and w.session is second and len(w.sessions)==2
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Save)
    monkeypatch.setattr(w,'save',lambda:False)
    assert not w.close_tab(0) and w.session is second and len(w.sessions)==2
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Discard)
    assert w.close_tab(0) and w.session is second and first.closed


def test_exit_cancel_retains_all_tabs(window,qtbot,monkeypatch):
    w=window; w.controller.add('notes'); w.new(); w.controller.add('orders')
    original=w.session; decisions=iter([QMessageBox.Discard,QMessageBox.Cancel])
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:next(decisions))
    assert not w.close() and len(w.sessions)==2 and w.session is original
    assert all(session.controller.dirty for session in w.sessions)


def test_inactive_autosave_and_recovery_do_not_switch_or_count_time(window,qtbot,tmp_path):
    w=window; c=w.controller; note=c.add('notes'); first=w.session
    data=w.store.save(c.data,tmp_path/'first.ofd'); c.data=data; c.saved=deepcopy(data)
    c.update('notes',note,'content','后台保存'); first.last_autosave=time.monotonic()-w.config.get('autosave_minutes')*60-1
    w.new(); second=w.session; w.controller.add('notes')
    w.config.values.update(autosave=True,recovery=True)
    first.last_recovery=time.monotonic()-w.config.get('recovery_seconds')-1; second.last_recovery=time.monotonic()-w.config.get('recovery_seconds')-1
    seconds=c.data['metadata']['editing_seconds']; w.tick()
    assert w.session is second and c.data['metadata']['editing_seconds']==seconds
    assert read(first.store.path)[0]['notes'][0]['content']=='后台保存'
    assert not c.dirty and second.controller.dirty
    assert [p.stem for p in w.safety.candidates()]==[second.recovery_key]


def test_recovery_isolated_when_two_files_share_document_uuid(window,qtbot,tmp_path):
    w=window; path=tmp_path/'one.ofd'; Store().save(blank(),path)
    copy=tmp_path/'two.ofd'; copy.write_bytes(path.read_bytes())
    w.open_path(path); w.controller.add('notes',name='one'); first=w.session
    w.open_path(copy); w.controller.add('notes',name='two'); second=w.session
    assert first.controller.data['metadata']['document_id']==second.controller.data['metadata']['document_id']
    for session in w.sessions:session.last_recovery=time.monotonic()-w.config.get('recovery_seconds')-1
    w.tick(); records=w.safety.candidates()
    assert len(records)==2
    assert {w.safety.read_recovery(p)[0]['notes'][0]['name'] for p in records}=={'one','two'}
    first.controller.saved=deepcopy(first.controller.data)
    w.close_tab(0)
    assert [p.stem for p in w.safety.candidates()]==[second.recovery_key]


def test_restores_multiple_records_and_keeps_empty_recovery_dirty(window,qtbot,monkeypatch):
    w=window
    for _ in range(2):w.safety.write_recovery(blank(),Store())
    monkeypatch.setattr(QMessageBox,'exec',lambda self:0)
    monkeypatch.setattr(QMessageBox,'clickedButton',lambda self:next(b for b in self.buttons() if b.text()=='恢复编辑'))
    assert w.offer_recovery() and len(w.sessions)==2
    assert all(session.controller.dirty for session in w.sessions)


@pytest.mark.parametrize('width',[800,1280,1600])
def test_reset_layout_restores_initial_proportions_and_width_controls(window,qtbot,width):
    w=window; w.resize(width,800); w.reset_layout(); settle(qtbot)
    initial=w.splitter.sizes()
    w.splitter.setSizes([650,250,150]); w.remember_layout()
    w.toggle_pane('show_orders'); w.toggle_pane('show_notes'); settle(qtbot)
    dialog=SettingsDialog(w); qtbot.addWidget(dialog)
    dialog.tabs.setCurrentIndex(1); dialog.reset_category(); settle(qtbot)
    assert all(abs(a-b)<=2 for a,b in zip(initial,w.splitter.sizes()))
    assert [control.value() for control in dialog.width_controls]==[384,640,256]
    dialog.accept()


def test_dark_dialog_container_viewport_popup_palette_and_pixels(window,qtbot,tmp_path):
    w=window; w.config.values['theme']='深色'; w.apply_theme(); settle(qtbot)
    dialog=SettingsDialog(w); qtbot.addWidget(dialog); dialog.show(); settle(qtbot)
    assert QApplication.palette().color(QPalette.Base).name()==DARK['editor'].lower()
    page=dialog.forms['外观'].parentWidget()
    color=page.grab().toImage().pixelColor(2,2)
    assert color.name()==DARK['window'].lower()
    combo=dialog.controls['theme'][1]
    assert combo.view().palette().color(QPalette.Text).lightness()>180
    assert combo.view().palette().color(QPalette.Base).lightness()<100
    w.grab().save(str(tmp_path/'ui-tabs-dark.png'))
    dialog.grab().save(str(tmp_path/'ui-settings-dark.png'))
    dialog.reject()


def test_drag_payload_rejects_another_tab_even_for_same_card_ids(window):
    w=window
    class Event:
        def mimeData(self):return mime
    mime=QMimeData()
    mime.setData(MIME,json.dumps(['orders','id',w.session.recovery_key]).encode())
    assert payload(Event(),w)
    mime.setData(MIME,json.dumps(['orders','id','another-session']).encode())
    assert payload(Event(),w) is None


def test_deferred_session_recovery_is_detected_by_source_path(window,tmp_path,monkeypatch):
    w=window; path=tmp_path/'deferred.ofd'; data=Store().save(blank(),path)
    source=Store(); source.open(path)
    record=w.safety.write_recovery(data,source,'session-deferred')
    calls=[]
    monkeypatch.setattr(w,'offer_recovery',lambda paths:calls.extend(paths) or False)
    assert not w.open_path(path)
    assert calls==[record] and record.exists() and w.store.path is None


def test_cancel_layout_reset_restores_dragged_widths_and_hidden_state(window,qtbot):
    w=window; w.splitter.setSizes([480,430,300]); w.remember_layout(); settle(qtbot)
    original=w.splitter.sizes(); w.toggle_pane('show_notes'); settle(qtbot)
    dialog=SettingsDialog(w); qtbot.addWidget(dialog)
    dialog.reset_all(); settle(qtbot)
    assert w.panes['notes'].isVisible()
    dialog.reject(); settle(qtbot)
    assert w.panes['notes'].isHidden()
    w.toggle_pane('show_notes'); settle(qtbot)
    assert all(abs(a-b)<=2 for a,b in zip(original,w.splitter.sizes()))
