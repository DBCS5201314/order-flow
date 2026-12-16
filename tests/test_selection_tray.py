from copy import deepcopy
import pytest
from PySide6.QtWidgets import QMessageBox,QSystemTrayIcon
from PySide6.QtCore import Qt
from app.views.main_window import MainWindow
from app.services.config import Config
from app.views.settings import SettingsDialog


@pytest.fixture
def win(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    def cleanup(window):
        window.config.values['close_to_tray']=False
        for s in window.sessions:
            s.controller.saved=deepcopy(s.controller.data)
    qtbot.addWidget(w,before_close_func=cleanup)
    w.show()
    w.activateWindow()
    qtbot.wait(30)
    return w


@pytest.mark.parametrize('target',['text_blocks','notes'])
def test_focus_deselects_previous_editor(win,qtbot,target):
    w=win
    c=w.controller
    order=c.add('orders')
    first=c.add('text_blocks',order)
    c.update('text_blocks',first,'content','one two three')
    second=c.add(target,order)
    qtbot.wait(40)
    prev=w.panes['text_blocks'].cards[first].editor
    other=w.panes[target].cards[second].editor
    prev.setFocus()
    prev.selectAll()
    pos=prev.textCursor().position()
    w.capture_editors()
    assert prev.textCursor().hasSelection()
    other.setFocus()
    qtbot.waitUntil(other.hasFocus)
    assert not prev.textCursor().hasSelection()
    assert prev.textCursor().position()==pos
    assert prev.toPlainText()=='one two three'
    assert w.editor_states['text_blocks',first][2]==pos
    w.render(capture=False)
    assert not w.panes['text_blocks'].cards[first].editor.textCursor().hasSelection()


def test_close_restore_exit_cancel(win,qtbot,monkeypatch):
    w=win
    w.config.values['tray_choice_seen']=True
    monkeypatch.setattr(QSystemTrayIcon,'isSystemTrayAvailable',staticmethod(lambda:True))
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.Cancel)
    w.controller.add('notes')
    assert not w.close()
    assert not w.isVisible() and w.tray.isVisible() and w.timer.isActive()
    w.record_time(True)
    assert not w.clock.running
    w.tray.activated.emit(QSystemTrayIcon.Trigger)
    assert w.isVisible() and not w.tray.isVisible()
    assert not w.close()
    w.tray.contextMenu().actions()[-1].trigger()
    assert w.isVisible() and w.controller.dirty and not w.exiting
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.Discard)
    assert w.exit_app() and not w.timer.isActive() and not w.tray.isVisible()


@pytest.mark.parametrize('available,enabled',[(False,True),(True,False)])
def test_close_normally(win,monkeypatch,available,enabled):
    monkeypatch.setattr(QSystemTrayIcon,'isSystemTrayAvailable',staticmethod(lambda:available))
    win.config.values['close_to_tray']=enabled
    assert win.close() and not win.timer.isActive()
    assert win.tray is None


def test_tray_setting(win):
    dlg=SettingsDialog(win)
    field=dlg.controls['close_to_tray'][1]
    assert field.isChecked()
    field.setChecked(False)
    dlg.accept()
    assert Config(win.config.root).get('close_to_tray') is False
    dlg=SettingsDialog(win)
    dlg.reset_all()
    assert dlg.controls['close_to_tray'][1].isChecked()
    dlg.reject()
    assert not win.config.get('close_to_tray')


@pytest.mark.parametrize('lang,label', [('zh_CN','收至托盘'),('en','Move to tray')])
def test_first_close_guide(win,monkeypatch,lang,label):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    win.switch_language(lang)
    monkeypatch.setattr(QSystemTrayIcon,'isSystemTrayAvailable',staticmethod(lambda:True))
    def select():
        box=QApplication.activeModalWidget()
        button=next((b for b in box.buttons() if b.text()==label),None)
        if button is None:box.reject()
        else:button.click()
    QTimer.singleShot(0,select)
    assert not win.close()
    assert not win.isVisible() and win.tray.isVisible()
    assert Config(win.config.root).get('tray_choice_seen')
    win.restore_from_tray()
    monkeypatch.setattr(win,'choose_close_behavior',lambda:pytest.fail('repeated prompt'))
    assert not win.close() and not win.isVisible()


def test_first_close_cancel_then_quit_checks_edits(win,monkeypatch):
    monkeypatch.setattr(QSystemTrayIcon,'isSystemTrayAvailable',staticmethod(lambda:True))
    win.controller.add('notes')
    monkeypatch.setattr(win,'choose_close_behavior',lambda:'cancel')
    assert not win.close() and win.isVisible() and not win.tray.isVisible()
    assert not win.config.get('tray_choice_seen')
    monkeypatch.setattr(win,'choose_close_behavior',lambda:'quit')
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.Cancel)
    assert not win.close() and win.isVisible() and win.controller.dirty
    assert not Config(win.config.root).get('close_to_tray')
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.Discard)
    assert win.close()
