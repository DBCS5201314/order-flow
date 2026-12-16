"""Frozen-runtime check, also callable from source. Does not touch real user settings."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import traceback
from PySide6.QtCore import QTimer,QEventLoop
from app.services.config import Config
from app.storage.toml_store import read
from app.views.main_window import MainWindow


def run(app,report):
    report = Path(report).resolve()
    workspace = tempfile.TemporaryDirectory(prefix='order-flow-smoke-')
    # The test closes the last window and then restores it in the same process.
    # Only finish the event loop once the smoke report has been written.
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow(Config(Path(workspace.name)/'config'),recover=False)
    window.show()
    def check():
        code = 0
        try:
            assert window.startup(), '首次教程打开失败'
            assert window.tutorial_document and window.store.path is None
            assert window.config.get('language') == 'en' and window.file_menu.title() == 'File'
            assert window.controller.data['orders'][0]['name'] == '01 Welcome'
            assert window.new(), '教程后新建失败'
            c = window.controller
            root = c.add('orders',name='第一章')
            child = c.add('orders',root,name='子条例')
            text = c.add('text_blocks',child,name='纯文本')
            c.update('text_blocks',text,'content','中文 😀\n\t引号 " 反斜杠 \\')
            port = c.add('text_blocks',child,name='port')
            c.update('text_blocks',port,'content','8080')
            c.add('notes',name='独立便签')
            path = Path(workspace.name)/'中文文档.ofd'
            window.store.path = path
            assert window.save(), '窗口保存流程失败'
            data = deepcopy(c.data)
            assert read(path)[0] == data
            from app.storage.markdown_export import render_markdown,write_markdown
            markdown = render_markdown(data)
            exported = path.with_suffix('.md')
            write_markdown(exported,markdown)
            assert exported.read_text(encoding='utf-8') == markdown
            assert '### 子条例' in markdown and data['text_blocks'][0]['content'] in markdown
            assert data['metadata']['document_id'] not in markdown
            from app.storage.config_export import render_config,write_config
            import tomlkit
            configuration = path.with_name('中文文档.toml')
            write_config(configuration,render_config(data))
            values = tomlkit.parse(configuration.read_text(encoding='utf-8')).unwrap()
            assert values['第一章']['子条例']['port'] == 8080
            assert values['第一章']['子条例']['纯文本'] == data['text_blocks'][0]['content']
            assert c.data == data and path.samefile(window.store.path)
            assert not c.dirty
            assert window.open_path(path), '窗口重新打开流程失败'
            assert c.data == data
            window.render()
            app.processEvents()
            window.switch_language('en',persist=False)
            assert window.file_menu.title() == 'File'
            assert window.panes['orders'].title.text() == 'Orders'
            assert c.data['text_blocks'] == data['text_blocks']
            assert not c.dirty
            from app.views.settings import SettingsDialog
            preferences = SettingsDialog(window)
            assert preferences.windowTitle() == 'Settings — Order Flow'
            assert preferences.controls['theme'][1].currentData() == '海洋蓝'
            assert preferences.controls['order_name'][1].text() == 'New Order'
            preferences.reject()
            app.processEvents()
            window.grab().save(str(report.with_name(report.stem+'-en.png')))
            assert window.open_tutorial(language='en'), '英语教程打开失败'
            assert window.controller.data['orders'][0]['name'] == '01 Welcome'
            assert window.store.path is None and not window.controller.dirty
            window.grab().save(str(report.with_name(report.stem+'-tutorial-en.png')))
            window.switch_language('zh_CN',persist=False)
            assert window.open_tutorial(language='zh_CN')
            assert window.file_menu.title() == '文件'
            window.grab().save(str(report.with_suffix('.png')))
            # Regress the two offline tutorial entry points reported to freeze.
            def settle():
                loop=QEventLoop();QTimer.singleShot(160,loop.quit);loop.exec()
            hint=next(item['id'] for item in window.controller.data['text_blocks'] if not item['expanded'])
            window.panes['text_blocks'].cards[hint].arrow.click();settle()
            assert window.panes['text_blocks'].cards[hint].editor is not None
            saving=next(item['id'] for item in window.controller.data['orders'] if item['name'].startswith('07'))
            window.panes['orders'].cards[saving].select();settle()
            for pane in window.panes.values():
                for card in pane.cards.values():
                    assert not card.height_timer.isActive()
                    if card.editor:
                        assert not card.editor.horizontalScrollBar().isVisible()
                        assert not card.editor.verticalScrollBar().isVisible()
            assert len(window.sessions) == 4, '多文件标签未保留'
            original = next(session for session in window.sessions if session.controller is c)
            window.tabs.setCurrentIndex(window.sessions.index(original))
            assert window.controller is c and path.samefile(window.store.path)
            assert c.data['text_blocks'] == data['text_blocks'], '切换标签后正文变化'
            assert not c.dirty
            window.network.show();room_dialog=window.network.dialog
            assert room_dialog.tabs.count()==5 and window.network.host is None and window.network.client is None
            window.switch_language('en',persist=False)
            assert window.network_action.text()=='Connect' and room_dialog.tabs.tabText(4)=='Connection guide'
            room_dialog.close()
            # Reset defaults must translate the room button through the same path.
            window.switch_language('zh_CN',persist=False)
            preferences=SettingsDialog(window);preferences.reset_all()
            assert window.network_action.text()=='Connect'
            preferences.reject()
            assert window.network_action.text()=='联机'
            window.activateWindow();settle()
            from PySide6.QtCore import QEvent,Qt
            from PySide6.QtGui import QKeyEvent
            app.sendEvent(window,QKeyEvent(QEvent.KeyPress,Qt.Key_F8,Qt.NoModifier))
            assert window.network_peek.frame.isVisible() and window.network.dialog is None
            app.sendEvent(window,QKeyEvent(QEvent.KeyRelease,Qt.Key_F8,Qt.NoModifier))
            assert not window.network_peek.frame.isVisible() and window.network.dialog is None
            for session in window.sessions:
                session.controller.saved = deepcopy(session.controller.data)
            config_root = window.config.root
            # Closing via X can wait indefinitely for a first-run tray choice.
            # Exercise the same explicit Quit command as the File menu.
            print('Smoke: quit and restore workspace',flush=True)
            assert window.exit_app(), '退出未保存标签列表'
            reopened = MainWindow(Config(config_root),recover=False)
            try:
                reopened.show()
                assert reopened.startup(), '上次标签恢复失败'
                # Restoring a workspace resolves paths, including Windows 8.3
                # aliases. Check file identity separately from the tab count.
                count = len(reopened.sessions)
                assert count == 4, f'Expected 4 restored tabs, got {count}'
                assert reopened.store.path is not None, 'Restored active tab has no project file'
                assert path.samefile(reopened.store.path), 'Restored active tab points to another file'
                assert reopened.controller.data['metadata']['document_id'] == data['metadata']['document_id'], 'Restored document ID changed'
                assert reopened.controller.data['text_blocks'] == data['text_blocks'], 'Restored text blocks changed'
            finally:
                for session in reopened.sessions:
                    session.controller.saved = deepcopy(session.controller.data)
                reopened.exit_app()
            result = dict(status='passed',frozen=bool(getattr(__import__('sys'),'frozen',False)),
                          version=app.applicationVersion(),platform=__import__('platform').platform(),checks=['native-window','unicode-save-reopen','three-panes','live-zh-en-switch','preferences-i18n','user-content-preserved','first-run-tutorial','bilingual-tutorial-resources','multiple-documents','tab-switch-data-preserved','markdown-export','toml-config-export','english-first-launch','reopen-previous-tabs','offline-tutorial-expand-save-section-stable','room-guide-en-zh','reset-connect-translation','f8-release-status-peek'])
        except Exception:
            result = dict(status='failed',details=traceback.format_exc())
            code = 1
        report.parent.mkdir(parents=True,exist_ok=True)
        report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        for session in window.sessions:
            session.controller.saved = deepcopy(session.controller.data)
        if window.isVisible():
            window.exit_app()
        workspace.cleanup()
        app.exit(code)
    QTimer.singleShot(250,check)
    return app.exec()
