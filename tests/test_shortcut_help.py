from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QLabel

from app.services.config import Config
from app.services.i18n import EN
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog, SHORTCUT_GROUPS


def test_shortcut_help_tracks_actions_and_language(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path),False)
    w.config.values['close_to_tray']=False
    qtbot.addWidget(w)
    dialog=SettingsDialog(w)
    qtbot.addWidget(dialog)
    page=dialog.forms['快捷键'].parentWidget()
    keys={QKeySequence(key).toString() for label in page.findChildren(QLabel,'shortcutKey')
          for key in label.text().split(' / ')}
    actions={seq.toString() for action in w.findChildren(QAction) for seq in action.shortcuts()}
    assert {'Ctrl+D','Ctrl+Shift+Z','Alt+F4','Ctrl+Shift+E'} <= actions <= keys
    assert {'F8','Ctrl+V','Enter','Esc'} <= keys
    sources={title for title,_ in SHORTCUT_GROUPS}
    sources.update(desc for _,rows in SHORTCUT_GROUPS for _,desc in rows)
    assert sources <= EN.keys()
    for language in ('zh_CN','en'):
        dialog.live('language',language)
        assert dialog.tabs.tabText(4)==("Shortcuts" if language=="en" else "快捷键")
        texts={label.text() for label in page.findChildren(QLabel)}
        assert {EN[s] if language=='en' else s for s in sources} <= texts
