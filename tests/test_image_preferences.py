import base64
from copy import deepcopy

import pytest
from PySide6.QtCore import Qt, QBuffer, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QDialogButtonBox
from app.services.config import Config
from app.services.tutorials import load_tutorial
from app.views.main_window import MainWindow
from app.views.image_preview import ImagePreview
from app.views.settings import SettingsDialog
from app.views.transfer import decode_picture


@pytest.fixture
def win(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path),False)
    def clean(window):
        window.config.values['close_to_tray']=False
        for s in window.sessions:s.controller.saved=deepcopy(s.controller.data)
    qtbot.addWidget(w,before_close_func=clean)
    w.show()
    w.resize(1000,700)
    w.controller.load(load_tutorial('en'))
    w.render()
    qtbot.wait(40)
    return w


@pytest.mark.parametrize('width,height',[(5200,360),(320,5100),(40,24)])
def test_preview_source_fit_and_zoom(qtbot,width,height):
    img=QImage(width,height,QImage.Format_RGB32)
    img.fill(Qt.green)
    buf=QBuffer()
    buf.open(QIODevice.WriteOnly)
    assert img.save(buf,'PNG')
    uri='data:image/png;base64,'+base64.b64encode(buf.data()).decode('ascii')
    dlg=ImagePreview(None,'photo',decode_picture(uri,None))
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.wait(35)
    view=dlg.view
    assert view.photo.pixmap().size()==img.size()
    def fits():
        boundary=view.mapFromScene(view.sceneRect()).boundingRect()
        assert view.viewport().rect().adjusted(-1,-1,1,1).contains(boundary)
    fits()
    qtbot.keyClick(view,Qt.Key_1)
    assert view.ratio()==pytest.approx(1)
    qtbot.keyClick(view,Qt.Key_Plus)
    assert view.ratio()>1
    if width>4096:assert view.horizontalScrollBar().maximum()>0
    if height>4096:assert view.verticalScrollBar().maximum()>0
    qtbot.keyClick(view,Qt.Key_0)
    dlg.resize(600,400)
    qtbot.wait(30)
    fits()
    qtbot.keyClick(view,Qt.Key_F11)
    qtbot.waitUntil(dlg.isFullScreen)
    qtbot.keyClick(view,Qt.Key_Escape)
    assert dlg.isVisible() and not dlg.isFullScreen()
    qtbot.keyClick(view,Qt.Key_Escape)
    assert not dlg.isVisible()


def test_nonvisual_preferences_apply_and_cancel(win,qtbot,monkeypatch):
    w=win
    dlg=SettingsDialog(w)
    qtbot.addWidget(dlg)
    dlg.show()
    def unexpected(*a,**kw):pytest.fail('unnecessary global update')
    for attr in ['apply_theme','render','switch_language','update_desktop_shortcut']:
        monkeypatch.setattr(w,attr,unexpected)
    field=dlg.controls['backup_dir'][1]
    for value in ['a','ab','abc']:field.setText(value)
    dlg.apply_button.click()
    assert dlg.isVisible() and Config(w.config.root).get('backup_dir')=='abc'
    field.setText('other')
    dlg.reject()
    assert w.config.get('backup_dir')=='abc'


def test_quick_font_apply_reuses_editors_and_preserves_documents(win,qtbot,monkeypatch):
    w=win
    first=w.session
    editor=next(card.editor for card in w.panes['text_blocks'].cards.values() if card.editor)
    w.new()
    order=w.controller.add('orders')
    ident=w.controller.add('text_blocks',order)
    qtbot.waitUntil(lambda:ident in w.panes['text_blocks'].cards)
    card=w.panes['text_blocks'].cards[ident]
    card.editor.setPlainText('keep text')
    before=deepcopy(w.controller.data['text_blocks'])
    d=SettingsDialog(w)
    qtbot.addWidget(d)
    calls=[]
    original=card.refresh_body_font
    def track(*a):
        calls.append(1)
        original(*a)
    monkeypatch.setattr(card,'refresh_body_font',track)
    for value in [13,14,15,16]:d.controls['body_size'][1].setValue(value)
    assert not calls
    d.apply_button.click()
    assert calls==[1] and first in w._parked_views
    assert Config(w.config.root).get('body_size')==16
    d.controls['body_size'][1].setValue(20)
    d.reject()
    qtbot.wait(180)
    assert calls==[1] and card.editor.font().pointSize()==16
    assert w.controller.data['text_blocks']==before
    w.tabs.setCurrentIndex(0)
    assert editor.font().pointSize()==16


def test_failure_keeps_dialog_and_allows_retry(win,qtbot,monkeypatch):
    d=SettingsDialog(win)
    qtbot.addWidget(d)
    d.show()
    messages=[]
    monkeypatch.setattr(win,'error',messages.append)
    d.controls['backup_count'][1].setValue(15)
    with monkeypatch.context() as m:
        def fail():raise OSError('read only')
        m.setattr(win.config,'save',fail)
        d.accept()
    assert messages and d.isVisible()
    d.accept()
    assert d.result()==QDialog.Accepted and Config(win.config.root).get('backup_count')==15


@pytest.mark.parametrize('lang',['zh_CN','en'])
def test_card_actions_and_help(win,qtbot,lang):
    w=win
    w.switch_language(lang)
    w.clips.choose('orders',w.controller.selected)
    for _ in range(2):w.populate_card_actions()
    labels=[a.text().split('\t')[0] for a in w.card_actions.actions()]
    assert ('粘贴为子级' if lang=='zh_CN' else 'Paste as children') in labels
    assert any(a.menu() for a in w.card_actions.actions())
    body='\n'.join(b['content'] for b in load_tutorial(lang)['text_blocks'])
    assert all(x in body for x in ('Ctrl+Shift+V','Ctrl+X','F11','100%',w.card_actions.title()))
    d=SettingsDialog(w)
    qtbot.addWidget(d)
    assert d.apply_button==d.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply)


def test_open_full_picture_from_card(win,qtbot,monkeypatch):
    from app.views.transfer import add_picture
    from PySide6.QtWidgets import QFileDialog
    img=QImage(5300,400,QImage.Format_RGB32)
    img.fill(Qt.blue)
    path=win.config.root/'test.png'
    assert img.save(str(path),'PNG')
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**kw:(str(path),''))
    add_picture(win)
    ident=win.controller.data['text_blocks'][-1]['id']
    qtbot.waitUntil(lambda:ident in win.panes['text_blocks'].cards)
    seen=[]
    def inspect(dialog):
        dialog.show()
        qtbot.wait(20)
        seen.append(dialog.view.photo.pixmap().width())
        qtbot.mouseDClick(dialog.view.viewport(),Qt.LeftButton)
        seen.append(dialog.view.ratio())
        dialog.close()
    monkeypatch.setattr(ImagePreview,'exec',inspect)
    win.panes['text_blocks'].cards[ident].image_button.click()
    assert seen==[5300,1.0]


def _wheel_over(widget,delta=-120):
    from PySide6.QtCore import QPoint,QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    pos=widget.rect().center()
    event=QWheelEvent(QPointF(pos),QPointF(widget.mapToGlobal(pos)),QPoint(),QPoint(0,delta),
                      Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
    QApplication.sendEvent(widget,event)


@pytest.mark.parametrize('focused',[False,True])
def test_preference_wheel_scrolls_without_editing_settings(win,qtbot,focused):
    from PySide6.QtWidgets import QComboBox,QSpinBox
    d=SettingsDialog(win)
    qtbot.addWidget(d)
    d.resize(740,420)
    d.show()
    qtbot.waitUntil(d.isVisible)
    before=deepcopy(d.config.values)
    for index in range(d.tabs.count()):
        d.tabs.setCurrentIndex(index)
        page=d.tabs.currentWidget()
        for field in page.findChildren(QComboBox)+page.findChildren(QSpinBox):
            page.ensureWidgetVisible(field)
            if focused:field.setFocus()
            else:d.tabs.tabBar().setFocus()
            value=field.value if isinstance(field,QSpinBox) else field.currentIndex
            original=value()
            for delta in (-120,120):
                _wheel_over(field,delta)
                assert value()==original,field.objectName()
            if field.lineEdit():
                _wheel_over(field.lineEdit())
                assert value()==original
    assert d.config.values==before
    assert not d.preview_timer.isActive()
    d.reject()


def test_font_settings_wheel_moves_page_and_keyboard_still_edits(win,qtbot):
    d=SettingsDialog(win)
    qtbot.addWidget(d)
    d.resize(740,420)
    d.show()
    page=d.tabs.currentWidget()
    field=d.controls['ui_size'][1]
    bar=page.verticalScrollBar()
    qtbot.waitUntil(lambda:bar.maximum()>0)
    page.ensureWidgetVisible(field)
    field.setFocus()
    start=bar.value()
    original=field.value()
    _wheel_over(field,120 if start else -120)
    assert field.value()==original
    assert bar.value()!=start
    qtbot.keyClick(field,Qt.Key_Up)
    assert field.value()==original+1
    d.reject()


def test_open_font_popup_scrolls_independently(win,qtbot):
    d=SettingsDialog(win)
    qtbot.addWidget(d)
    d.resize(740,420)
    d.show()
    field=d.controls['ui_font'][1]
    page=d.tabs.currentWidget()
    page.ensureWidgetVisible(field)
    # Headless Qt can expose no system fonts. An empty combo refuses to open.
    # Populate only this test widget and keep the real popup and wheel handling.
    from PySide6.QtCore import QSignalBlocker
    with QSignalBlocker(field):
        field.clear()
        field.addItems([f'Test Family {i:03d}' for i in range(128)])
        field.setCurrentIndex(0)
    field.setMaxVisibleItems(3)
    assert field.count()==128
    field.showPopup()
    try:
        view=field.view()
        qtbot.waitUntil(view.isVisible)
        bar=view.verticalScrollBar()
        qtbot.waitUntil(lambda:bar.maximum()>0)
        start=bar.value()
        page_pos=page.verticalScrollBar().value()
        original=field.currentFont().family()
        _wheel_over(view.viewport(),120 if start else -120)
        assert bar.value()!=start
        assert field.currentIndex()==0
        assert page.verticalScrollBar().value()==page_pos
        assert field.currentFont().family()==original
    finally:
        field.hidePopup()
        d.reject()
