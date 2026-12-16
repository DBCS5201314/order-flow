import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app.views.main_window import MainWindow
from app.views.transfer import Transfer
from app.services.config import Config


@pytest.fixture
def main(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path),False)
    qtbot.addWidget(w)
    w.config.values['close_to_tray']=False
    w.show()
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    return w


def test_file_menu_and_exchange_shortcuts(main,qtbot,monkeypatch):
    seen=[]
    monkeypatch.setattr(Transfer,'exec',lambda d:seen.append(d.direction.currentIndex()))
    for lang,title in [('zh_CN','导入与导出…'),('en','Import and export…')]:
        main.switch_language(lang)
        actions=[a for a in main.file_menu.actions() if not a.isSeparator()]
        assert len(actions)==11
        assert all(not any(x in a.text() for x in ('Markdown','TOML','图片','表格','Add image','Add table','复制条例','Duplicate order')) for a in actions)
        next(a for a in actions if a.text()==title).trigger()
        for key in (Qt.Key_I,Qt.Key_E):
            qtbot.keyClick(main,key,Qt.ControlModifier|Qt.ShiftModifier)
        assert seen[-3:]==[0,0,1]


def test_transfer_keeps_prompt_and_both_formats(main,qtbot):
    d=Transfer(main)
    qtbot.addWidget(d)
    d.show()
    d.prompt_button.click()
    assert '<!-- blue -->' in QApplication.clipboard().text() and d.isVisible()
    d.format.setCurrentIndex(1)
    assert 'toml' in d.format.currentText() and not d.prompt_button.isVisible()
    d.direction.setCurrentIndex(1)
    assert d.images.currentIndex()==0
    d.format.setCurrentIndex(0)
    assert d.prompt_button.isVisible() and d.profile.isVisible()
    d.reject()


def test_panel_shortcuts_and_duplicate(main,qtbot):
    pane=main.panes['text_blocks']
    clicks=[]
    for button,key in [(pane.add_image,Qt.Key_P),(pane.add_table,Qt.Key_T)]:
        button.clicked.disconnect()
        button.clicked.connect(lambda checked=False,k=key:clicks.append(k))
        qtbot.keyClick(main,key,Qt.ControlModifier|Qt.ShiftModifier)
    assert not clicks
    main.controller.add('orders')
    qtbot.waitUntil(pane.add_table.isEnabled)
    for key in (Qt.Key_P,Qt.Key_T):
        qtbot.keyClick(main,key,Qt.ControlModifier|Qt.ShiftModifier)
    assert clicks==[Qt.Key_P,Qt.Key_T]
    qtbot.keyClick(main,Qt.Key_D,Qt.ControlModifier)
    assert len(main.controller.data['orders'])==2
    main.controller.saved=main.controller.data.copy()
