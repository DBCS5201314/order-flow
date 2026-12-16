import time
from copy import deepcopy
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
from app.services.config import Config
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog
from app.storage.toml_store import read


@pytest.fixture
def window(qtbot,tmp_path):
    config=Config(tmp_path/'config'); config.values['language']='zh_CN'
    w = MainWindow(config,False)
    qtbot.addWidget(w,before_close_func=lambda obj:[setattr(session.controller,'saved',deepcopy(session.controller.data)) for session in obj.sessions]); w.show(); w.activateWindow(); qtbot.wait(20)
    yield w
    for session in w.sessions:
        session.controller.saved = deepcopy(session.controller.data)
    w.close()


def flush(qtbot):
    qtbot.wait(35)


def test_three_panes_add_rename_and_editor_isolation(window,qtbot):
    w = window
    assert not w.panes['text_blocks'].plus.isEnabled()
    qtbot.mouseClick(w.panes['orders'].plus,Qt.LeftButton); flush(qtbot)
    a = w.controller.selected
    card = w.panes['orders'].cards[a]
    assert card.name_edit.isVisible()
    card.name_edit.setText('第一章'); qtbot.keyClick(card.name_edit,Qt.Key_Return)
    assert w.controller.item('orders',a)['name'] == '第一章'
    qtbot.mouseClick(w.panes['text_blocks'].plus,Qt.LeftButton); flush(qtbot)
    text = w.controller.data['text_blocks'][0]['id']
    card = w.panes['text_blocks'].cards[text]
    qtbot.keyClick(card.name_edit,Qt.Key_Escape)
    editor = card.editor
    editor.setFocus(); editor.setPlainText('中文😀\n\t  "引号" \\ 路径\n')
    assert w.controller.item('text_blocks',text)['content'] == editor.toPlainText()
    b = w.controller.add('orders'); flush(qtbot)
    assert not w.panes['text_blocks'].cards
    w.controller.select(a); flush(qtbot)
    assert w.panes['text_blocks'].cards[text].editor.toPlainText() == '中文😀\n\t  "引号" \\ 路径\n'
    assert len(w.controller.data['orders']) == 2


def test_plus_right_click_never_adds_and_delete_undo(window,qtbot,monkeypatch):
    w = window; c = w.controller
    a = c.add('orders'); b = c.add('orders',a); text = c.add('text_blocks',b)
    note = c.add('notes'); flush(qtbot)
    prompts = []
    def yes(*args,**kwargs): prompts.append(args[2]); return QMessageBox.Yes
    monkeypatch.setattr(QMessageBox,'question',yes)
    qtbot.mouseClick(w.panes['orders'].cards[a].plus,Qt.RightButton); flush(qtbot)
    assert not c.data['orders'] and not c.data['text_blocks']
    assert len(c.data['notes']) == 1
    assert '后代条例：1' in prompts[0] and '关联文本：1' in prompts[0]
    c.undo(); flush(qtbot)
    assert c.item('orders',a) and c.item('orders',b) and c.item('text_blocks',text)
    assert c.item('notes',note)


def test_collapse_preserves_content_and_cursor(window,qtbot):
    w = window; c = w.controller
    a = c.add('orders'); text = c.add('text_blocks',a); c.update('text_blocks',text,'content','0123456789\n正文')
    flush(qtbot)
    editor = w.panes['text_blocks'].cards[text].editor
    cursor = editor.textCursor(); cursor.setPosition(5); editor.setTextCursor(cursor)
    qtbot.mouseClick(w.panes['text_blocks'].cards[text].arrow,Qt.LeftButton); flush(qtbot)
    assert w.panes['text_blocks'].cards[text].editor is None
    qtbot.mouseClick(w.panes['text_blocks'].cards[text].arrow,Qt.LeftButton); flush(qtbot)
    editor = w.panes['text_blocks'].cards[text].editor
    assert editor.toPlainText() == '0123456789\n正文' and editor.textCursor().position() == 5


def test_editor_unified_undo_and_delete_key(window,qtbot):
    w = window; c = w.controller
    a = c.add('orders'); text = c.add('text_blocks',a); flush(qtbot)
    editor = w.panes['text_blocks'].cards[text].editor; editor.setFocus()
    qtbot.keyClicks(editor,'abc'); assert c.item('text_blocks',text)['content'] == 'abc'
    qtbot.keyClick(editor,Qt.Key_Z,Qt.ControlModifier); flush(qtbot)
    assert c.item('text_blocks',text)['content'] == ''
    c.undo(True); flush(qtbot)
    editor = w.panes['text_blocks'].cards[text].editor
    editor.setFocus(); cursor = editor.textCursor(); cursor.setPosition(0); editor.setTextCursor(cursor)
    qtbot.keyClick(editor,Qt.Key_Delete); flush(qtbot)
    assert c.item('text_blocks',text)['content'] == 'bc' and len(c.data['text_blocks']) == 1


def test_rename_cancel_empty_and_focus_commit(window,qtbot):
    w = window; a = w.controller.add('orders'); flush(qtbot)
    card = w.panes['orders'].cards[a]; card.rename()
    card.name_edit.setText('取消的名称'); qtbot.keyClick(card.name_edit,Qt.Key_Escape)
    assert w.controller.item('orders',a)['name'] == '新建条例'
    card.rename(); card.name_edit.setText('  '); qtbot.keyClick(card.name_edit,Qt.Key_Return)
    assert w.controller.item('orders',a)['name'] == '新建条例'
    card.rename(); card.name_edit.setText('失焦提交'); w.panes['notes'].plus.setFocus(); flush(qtbot)
    assert w.controller.item('orders',a)['name'] == '失焦提交'


def test_theme_color_layout_config_isolation(window,qtbot):
    w = window; c = w.controller
    a = c.add('orders'); c.update('orders',a,'color','#CB8A4B'); flush(qtbot)
    before = deepcopy(c.data)
    w.config.values['theme'] = '深色'; w.apply_theme(); flush(qtbot)
    assert c.data == before and '#cb8a4b' in w.panes['orders'].cards[a].styleSheet().lower()
    w.toggle_pane('show_orders'); assert w.panes['orders'].isHidden()
    w.reset_layout(); assert not w.panes['orders'].isHidden()
    w.resize(800,480); flush(qtbot)
    assert w.panes['text_blocks'].width() >= 240
    dialog = SettingsDialog(w)
    dialog.controls['theme'][1].setCurrentText('极简浅色')
    assert w.config.get('theme') == '极简浅色'
    dialog.reject(); assert w.config.get('theme') == '深色'
    assert c.item('orders',a)['color'] == '#CB8A4B'


def test_save_reopen_save_as_and_failure_prompt(window,qtbot,tmp_path,monkeypatch):
    w = window; a = w.controller.add('orders'); flush(qtbot)
    path = tmp_path/'中文文档.ofd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),'Order Flow'))
    assert w.save() and not w.controller.dirty
    old_id = w.controller.data['metadata']['document_id']
    w.controller.add('notes'); flush(qtbot)
    original = path.read_bytes(); copy_path = tmp_path/'副本.ofd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(copy_path),'Order Flow'))
    assert w.save(True)
    assert w.controller.data['metadata']['document_id'] != old_id and path.read_bytes() == original
    assert w.open_path(copy_path); flush(qtbot)
    assert len(w.controller.data['notes']) == 1
    w.controller.update('orders',a,'name','修改')
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Save)
    monkeypatch.setattr(w,'error',lambda text:None)
    def fail(*a,**k): raise OSError('不可写')
    monkeypatch.setattr(w.store,'save',fail)
    assert not w.close_document() and w.controller.active and w.controller.dirty


def test_unsaved_cancel_new_and_close(window,qtbot,monkeypatch):
    w = window; a = w.controller.add('orders'); flush(qtbot)
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Cancel)
    original=w.session
    assert w.new() and len(w.sessions)==2 and original.controller.item('orders',a)
    assert not w.close() and w.isVisible() and len(w.sessions)==2
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Discard)
    assert w.close_document() and w.controller is original.controller
    assert w.close_document() and not w.controller.active
    assert w.new() and w.controller.active and not w.controller.data['notes']


def test_auto_save_and_independent_recovery(window,qtbot,tmp_path):
    w = window; w.controller.add('notes'); flush(qtbot)
    w.config.values.update(autosave=False,recovery=True)
    w.last_recovery=time.monotonic()-w.config.get('recovery_seconds')-1; w.tick()
    assert len(w.safety.candidates()) == 1 and w.store.path is None
    path = tmp_path/'auto.ofd'; data = w.store.save(w.controller.data,path)
    w.controller.data = data; w.controller.saved = deepcopy(data)
    note = w.controller.data['notes'][0]['id']
    w.controller.update('notes',note,'content','自动保存')
    w.config.values['autosave'] = True; w.last_autosave=time.monotonic()-w.config.get('autosave_minutes')*60-1; w.tick()
    assert read(path)[0]['notes'][0]['content'] == '自动保存'
    assert not w.safety.candidates()


def test_text_input_never_rebuilds_editors_and_note_isolation(window,qtbot):
    w = window; c = w.controller
    a = c.add('orders'); b = c.add('orders'); text = c.add('text_blocks',a)
    note = c.add('notes'); c.select(a); flush(qtbot)
    editor = w.panes['text_blocks'].cards[text].editor
    note_editor = w.panes['notes'].cards[note].editor
    editor.setPlainText('正文')
    assert w.panes['text_blocks'].cards[text].editor is editor
    c.select(b); flush(qtbot)
    assert w.panes['notes'].cards[note].editor is note_editor
    c.expand('orders',a,False); flush(qtbot)
    assert w.panes['notes'].cards[note].editor is note_editor


def test_individual_color_repaints_only_target_and_preserves_notes(window,qtbot):
    w = window; c = w.controller
    a = c.add('orders'); x = c.add('text_blocks',a); y = c.add('text_blocks',a); n = c.add('notes'); flush(qtbot)
    other_editor = w.panes['text_blocks'].cards[y].editor
    note_editor = w.panes['notes'].cards[n].editor
    c.update('text_blocks',x,'color','#B79B57'); flush(qtbot)
    card = w.panes['text_blocks'].cards[x]
    # Pixels verify QWidget painting, rather than just checking a style string.
    pixel = card.grab().toImage().pixelColor(card.width()//2,7).name()
    assert pixel == '#b79b57'
    assert w.panes['text_blocks'].cards[y].editor is other_editor
    assert w.panes['notes'].cards[n].editor is note_editor
    c.update('text_blocks',x,'color',None)
    assert 'color' not in c.item('text_blocks',x)


def test_background_file_job_keeps_event_loop_alive(window,qtbot):
    import threading
    import time
    from PySide6.QtCore import QTimer
    current = threading.get_ident(); ticks = []
    QTimer.singleShot(10,lambda:ticks.append(threading.get_ident()))
    def work():
        time.sleep(.06)
        return threading.get_ident()
    worker = window.perform_io('测试后台任务',work)
    assert worker != current and ticks == [current]
    assert not window.io_busy
    with pytest.raises(OSError):
        window.perform_io('测试失败',lambda:(_ for _ in ()).throw(OSError('模拟失败')))
    assert not window.io_busy


def test_long_plain_text_and_rich_clipboard(window,qtbot):
    from PySide6.QtCore import QMimeData
    w = window; a = w.controller.add('orders'); x = w.controller.add('text_blocks',a); flush(qtbot)
    editor = w.panes['text_blocks'].cards[x].editor
    text = '中文😀\t\n'*20000
    editor.setPlainText(text)
    assert w.controller.item('text_blocks',x)['content'] == text
    mime = QMimeData(); mime.setText('<b>纯文本</b>'); mime.setHtml('<b>渲染内容</b>')
    QApplication.clipboard().setMimeData(mime)
    editor.selectAll(); editor.paste()
    assert editor.toPlainText() == '<b>纯文本</b>'
    QApplication.clipboard().clear()


def test_recovery_startup_restores_without_overwriting_original(window,qtbot,tmp_path,monkeypatch):
    w = window; c = w.controller
    a = c.add('orders'); flush(qtbot)
    path = tmp_path/'原文件.ofd'
    c.data = w.store.save(c.data,path); c.saved = deepcopy(c.data)
    original = path.read_bytes()
    c.update('orders',a,'name','恢复编辑')
    recovery = w.safety.write_recovery(c.data,w.store)
    c.load(__import__('app.models.document',fromlist=['blank']).blank()); w.store = __import__('app.storage.toml_store',fromlist=['Store']).Store()
    monkeypatch.setattr(QMessageBox,'exec',lambda self:0)
    monkeypatch.setattr(QMessageBox,'clickedButton',lambda self:next(b for b in self.buttons() if b.text() == '恢复编辑'))
    w.offer_recovery(); flush(qtbot)
    assert c.item('orders',a)['name'] == '恢复编辑' and c.dirty
    assert path.read_bytes() == original and recovery.exists()


def test_name_click_does_not_start_drag_and_f2_works(window,qtbot):
    w = window; a = w.controller.add('orders'); flush(qtbot)
    card = w.panes['orders'].cards[a]
    qtbot.mouseClick(card.label,Qt.LeftButton)
    assert card.handle.origin is None and w.controller.selected == a
    qtbot.keyClick(card,Qt.Key_F2)
    assert card.name_edit.isVisible()
    card.name_edit.setText('F2 重命名'); qtbot.keyClick(card.name_edit,Qt.Key_Return)
    assert w.controller.item('orders',a)['name'] == 'F2 重命名'


def test_qt_normalized_characters_survive_edit_elsewhere(window,qtbot,tmp_path):
    from PySide6.QtGui import QTextCursor
    w = window; c = w.controller; a = c.add('orders'); x = c.add('text_blocks',a)
    original = '  中文\r\n第二行\r第三行\u2028分隔\u2029末尾\u00a0😀  '
    c.update('text_blocks',x,'content',original); flush(qtbot)
    editor = w.panes['text_blocks'].cards[x].editor
    editor.moveCursor(QTextCursor.End); editor.insertPlainText('新字')
    assert c.item('text_blocks',x)['content'] == original+'新字'
    data = w.store.save(c.data,tmp_path/'特殊字符.ofd')
    assert read(w.store.path)[0]['text_blocks'][0]['content'] == original+'新字'


def test_body_and_title_font_settings_reach_real_widgets(window,qtbot):
    w = window; a = w.controller.add('orders'); x = w.controller.add('text_blocks',a); flush(qtbot)
    w.config.values.update(body_size=18,title_size=20)
    w.apply_theme(); flush(qtbot)
    card = w.panes['text_blocks'].cards[x]
    assert card.editor.font().pointSize() == 18
    assert card.label.font().pointSize() == 20


@pytest.mark.parametrize('group',['notes','text_blocks','orders'])
def test_plus_confirm_even_if_empty(window,qtbot,monkeypatch,group):
    from PySide6.QtCore import QPoint
    w=window
    w.config.values.update(confirm_empty=False,confirm_delete=False)
    c=w.controller
    parent=c.add('orders') if group=='text_blocks' else None
    ident=c.add(group,parent,name='sample')
    flush(qtbot)
    plus=w.panes[group].cards[ident].plus
    assert '右键确认删除' in plus.toolTip()
    prompts=[]
    monkeypatch.setattr(QMessageBox,'question',lambda *args:prompts.append(args) or QMessageBox.No)
    qtbot.mousePress(plus,Qt.RightButton)
    assert not prompts
    qtbot.mouseRelease(plus,Qt.RightButton,pos=QPoint(-8,-8))
    assert not prompts
    qtbot.mouseClick(plus,Qt.RightButton)
    assert len(prompts)==1 and 'sample' in prompts[0][2] and prompts[0][-1]==QMessageBox.No
    assert c.item(group,ident) and len(c.data[group])==1
    w.switch_language('en')
    flush(qtbot)
    assert 'Right-click' in w.panes[group].cards[ident].plus.toolTip()


def test_text_plus_still_inserts_immediately_below(window,qtbot):
    c=window.controller
    order=c.add('orders')
    first=c.add('text_blocks',order)
    last=c.add('text_blocks',order)
    flush(qtbot)
    plus=window.panes['text_blocks'].cards[first].plus
    assert '在下方插入文本框' in plus.toolTip()
    qtbot.mouseClick(plus,Qt.LeftButton)
    flush(qtbot)
    ids=[x['id'] for x in c.data['text_blocks']]
    assert len(ids)==3 and ids[0]==first and ids[-1]==last
