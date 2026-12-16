from app.services.file_locations import dialog_directory
from app.views import transfer, project_files
from app.storage.container import Locked, MAGIC
from app.views import local_tools
from app.views.card_clipboard import CardClipboard
from app.storage.structured import render_profile
from copy import deepcopy
from pathlib import Path
import time
from app.controllers.session import DocumentSession
from PySide6.QtCore import Qt, QTimer, QByteArray, QEvent, QThreadPool
from PySide6.QtGui import QAction, QKeySequence, QFont, QColor, QActionGroup
from PySide6.QtWidgets import (QSystemTrayIcon,QStyle,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QMenuBar,QSizePolicy,QToolButton,
    QGridLayout,QSplitter,QFileDialog,QMessageBox,QApplication,QMenu,QColorDialog,QInputDialog,
    QPlainTextEdit,QLineEdit,QDialog,QDialogButtonBox,QTreeWidget,QTreeWidgetItem,QTabBar)
from app.controllers.document import Controller
from app.models.document import blank, clone, DocumentError
from app.storage.toml_store import Store, ConflictError, fingerprint, access_denied
from app.storage.markdown_export import render_markdown, write_markdown
from app.storage.config_export import render_config, write_config
from app.services.config import Config
from app.services.safety import Safety
from app.services.timer import SessionClock, duration
from app.themes.palette import stylesheet, palette, COLORS, widget_palette
from app.widgets.panes import Pane
from app.widgets.notice import NoticeStatusBar
from app.views.settings import SettingsDialog
from app.services.i18n import tr, bind, retranslate, set_language
from app.services.tutorials import load_tutorial, bundled_tutorial_language
from app.network.coordinator import NetworkCoordinator
from app.services.file_locations import suggested_output, in_application_directory


SESSION_FIELDS = ('controller','store','tutorial_document','document_label','clock',
    'editor_states','selected_card','last_autosave','last_recovery','recovery_error')


def session_field(name):
    return property(lambda self:getattr(self.session,name),
                    lambda self,value:setattr(self.session,name,value))


class MainWindow(QMainWindow):
    # Existing commands operate on the active document; each tab owns these values.
    for _field in SESSION_FIELDS:
        locals()[_field] = session_field(_field)

    def __init__(self,config=None,recover=True,startup_path=None):
        super().__init__()
        self.config = config or Config()
        set_language(self.config.get("language"))
        self.sessions = []
        self.session = self.make_session()
        self.network = NetworkCoordinator(self)
        self.startup_path = startup_path
        self._startup_handled = False
        self.safety = Safety(self.config)
        self.pending_render = False
        self.pending_groups = set()
        self._parked_views = {}
        self._highlighted = set()
        self.io_busy = False
        self.setWindowTitle('Order Flow')
        self.resize(1280,800)
        self.setMinimumSize(800,480)
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(12,10,12,12)
        layout.setSpacing(10)
        self.top = QWidget()
        self.top.setObjectName("topBar")
        self.top.setAttribute(Qt.WA_StyledBackground,True)
        top_row = QGridLayout(self.top)
        top_row.setColumnStretch(0,1)
        top_row.setColumnStretch(1,0)
        top_row.setColumnStretch(2,1)
        top_row.setColumnMinimumWidth(0,260)
        top_row.setColumnMinimumWidth(2,260)
        top_row.setContentsMargins(10,7,10,7)
        self.menu_bar = QMenuBar()
        self.menu_bar.setNativeMenuBar(False)
        self.file_menu = self.menu_bar.addMenu(tr('文件'))
        bind(self.file_menu,'title','文件')
        self.settings_menu = self.menu_bar.addMenu(tr('设置'))
        bind(self.settings_menu,'title','设置')
        self.network_action = QAction(tr('联机'),self)
        self.network_button = QToolButton()
        self.network_button.setObjectName('connectButton')
        self.network_button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.network_button.setDefaultAction(self.network_action)
        self.network_button.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.network_action.triggered.connect(self.network.show)
        bind(self.network_action,'toolTip','单击管理联机；按住 F8 查看状态，松手收起。')
        from app.widgets.network_info import NetworkPeek
        self.network_peek = NetworkPeek(self)
        self.menu_bar.setMinimumHeight(44)
        self.menu_bar.setMinimumWidth(1)
        # Reserve the Connect button separately from QMenuBar's overflow.
        # Only the menu should shrink when the translated text is wide.
        controls = QWidget()
        controls.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        left = QHBoxLayout(controls)
        left.setContentsMargins(0,0,0,0)
        left.setSpacing(8)
        self.menu_bar.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Preferred)
        left.addWidget(self.menu_bar)
        left.addWidget(self.network_button)
        self.version_button=QToolButton()
        self.version_button.setObjectName('versionButton')
        bind(self.version_button,'text','版本')
        self.version_button.clicked.connect(lambda:self.safe(lambda:local_tools.Versions(self).exec()))
        left.addWidget(self.version_button)
        left.addStretch()
        top_row.addWidget(controls,0,0)
        self.brand = QLabel()
        bind(self.brand,'text','条理条例')
        self.brand.setAlignment(Qt.AlignCenter)
        self.brand.setStyleSheet('font-size:18pt; font-weight:600;')
        top_row.addWidget(self.brand,0,1,Qt.AlignCenter)
        self.info = QLabel()
        self.info.setFixedWidth(260)
        self.info.setStyleSheet('font-size:10pt;')
        top_row.addWidget(self.info,0,2,Qt.AlignRight)
        layout.addWidget(self.top)
        self.tabs = QTabBar()
        self.tabs.setObjectName("documentTabs")
        self.tabs.setDrawBase(False)
        self.tabs.setTabsClosable(True)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideMiddle)
        self.tabs.currentChanged.connect(self.switch_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        layout.addWidget(self.tabs)
        self.tabs.addTab(tr('未命名.ofd'))
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(10)
        self.splitter.setChildrenCollapsible(False)
        self.panes = {}
        for group,title in [('orders',tr('条例栏')),('text_blocks',tr('文本栏')),('notes',tr('便签'))]:
            pane = Pane(self,group,title)
            self.panes[group] = pane
            self.splitter.addWidget(pane)
        layout.addWidget(self.splitter,1)
        self.setCentralWidget(root)
        self.setStatusBar(NoticeStatusBar(self,root))
        self.statusBar().hide()
        self.tray=None
        self.exiting=False
        self.clips=CardClipboard(self)
        self._cut_highlighted=set()
        self.create_menus()
        self.connect_session(self.session)
        self.render()
        self.apply_theme(False)
        self.apply_layout()
        self.splitter.splitterMoved.connect(self.remember_layout)
        geometry = self.config.values.get('geometry')
        if isinstance(geometry,str):
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        QApplication.instance().applicationStateChanged.connect(self.application_state)
        if recover:
            QTimer.singleShot(0,lambda:self.safe(self.startup))
        if self.config.warning:
            QTimer.singleShot(200,lambda:self.error(self.config.warning))

    def make_session(self):
        session = DocumentSession()
        self.sessions.append(session)
        return session

    def connect_session(self,session):
        def changed(kind):
            if self.session is session:
                self.on_change(kind)
            else:
                self.discard_view(session)
                self.update_tabs()
        session.controller.pair_handler=self.clips.undo_pair
        session.callback = changed
        session.controller.changed.connect(session.callback)

    def update_tabs(self,active_dirty=None):
        for index,session in enumerate(self.sessions):
            name = session.store.path.name if session.store.path else (session.document_label or tr('未命名.ofd'))
            if session.network_role:
                name = tr('断线：{v0}',v0=name) if session.network_role=='disconnected' else tr('联机：{v0}',v0=name)
            dirty=active_dirty if session is self.session and active_dirty is not None else session.controller.dirty
            title=name+(' *' if dirty else '')
            tip=str(session.store.path or name)
            if self.tabs.tabText(index)!=title:self.tabs.setTabText(index,title)
            if self.tabs.tabToolTip(index)!=tip:self.tabs.setTabToolTip(index,tip)

    def prepare_tab(self):
        # Reuse only an untouched empty placeholder. Never replace a user's document.
        if (not self.session.keep_empty and not self.store.path and not self.tutorial_document and not self.controller.dirty
                and not any(self.controller.data[group] for group in self.panes)):
            self.controller.active = True
            return
        session = self.make_session()
        self.connect_session(session)
        self.tabs.addTab(tr('未命名.ofd'))
        self.tabs.setCurrentIndex(len(self.sessions)-1)

    def discard_view(self,session):
        for view,_,_ in self._parked_views.pop(session,{}).values():
            view.deleteLater()

    def activate_view(self,target):
        # Only reuse settled, offline pages. Remote changes and pending structural
        # edits must be rendered from the model. Keep at most two inactive pages.
        if self.network.bound(target):
            self.discard_view(target)
        cached = self._parked_views.pop(target,None)
        keep = (not self.pending_render and not self.network.bound()
                and not self.session.closed and self.controller.active
                and 0 < sum(len(p.cards) for p in self.panes.values()) <= 400)
        if keep or cached:
            old = {group:pane.park_view() for group,pane in self.panes.items()}
            if keep:
                self._parked_views[self.session] = old
                if len(self._parked_views)>2:
                    self.discard_view(next(iter(self._parked_views)))
            else:
                for view,_,_ in old.values():
                    view.deleteLater()
        self.session = target
        if not cached:
            if keep:
                for pane in self.panes.values():
                    pane.create_view()
            self.render(capture=False)
            return
        self.pending_render = False
        self.pending_groups.clear()
        self.panes['text_blocks'].displayed_order = self.controller.selected
        for group,pane in self.panes.items():
            pane.restore_view(cached[group])
            pane.update_actions()
        self.refresh_selection()
        self.update_info()

    def switch_tab(self,index):
        if not hasattr(self,'panes') or index < 0 or index >= len(self.sessions):
            return
        target = self.sessions[index]
        if target is self.session:
            return
        if self.io_busy:
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(self.sessions.index(self.session))
            self.tabs.blockSignals(False)
            return
        self.commit()
        self.record_time(False)
        self.capture_editors()
        self.session.scrolls = {group:(pane.tree if group == 'orders' else pane.scroll).verticalScrollBar().value()
                               for group,pane in self.panes.items()}
        self.statusBar().clearMessage()
        self.activate_view(target)
        self.record_time()
        def restore():
            if self.session is target:
                for group,pane in self.panes.items():
                    (pane.tree if group == 'orders' else pane.scroll).verticalScrollBar().setValue(target.scrolls.get(group,0))
        QTimer.singleShot(0,restore)

    def close_tab(self,index):
        if self.io_busy or not 0 <= index < len(self.sessions):
            return False
        original = self.session
        self.tabs.setCurrentIndex(index)
        if not self.maybe_save():
            self.tabs.setCurrentIndex(self.sessions.index(original))
            return False
        self.network.close_session(self.session)
        self.clear_recovery()
        self.record_time(False)
        self.statusBar().clearMessage()
        closed = self.session
        if self.clips.source is closed:self.clips.clear()
        closed.closed = True
        closed.controller.changed.disconnect(closed.callback)
        self.tabs.blockSignals(True)
        self.tabs.removeTab(index)
        self.sessions.remove(closed)
        if not self.sessions:
            replacement = self.make_session()
            replacement.controller.active = False
            self.connect_session(replacement)
            self.tabs.addTab(tr('未命名.ofd'))
        target = original if original in self.sessions else self.sessions[min(index,len(self.sessions)-1)]
        self.tabs.setCurrentIndex(self.sessions.index(target))
        self.tabs.blockSignals(False)
        self.activate_view(target)
        self.record_time()
        return True

    def action(self,menu,title,callback,shortcut=None):
        action = QAction(title,self if shortcut else menu)
        bind(action,'text',title)
        if shortcut:
            action.setShortcuts([QKeySequence(x) for x in shortcut.split('|')])
        action.triggered.connect(lambda checked=False:self.safe(callback))
        menu.addAction(action)
        return action

    def create_menus(self):
        file=self.file_menu
        self.action(file,tr('新建'),self.new,'Ctrl+N')
        self.action(file,tr('打开…'),self.open_dialog,'Ctrl+O')
        self.recent_menu = file.addMenu(tr('最近打开的文件'))
        bind(self.recent_menu,'title','最近打开的文件')
        self.recent_menu.aboutToShow.connect(self.update_recent)
        file.addSeparator()
        self.action(file,tr('保存'),self.save,'Ctrl+S')
        self.action(file,tr('另存为…'),lambda:self.save(True),'Ctrl+Shift+S')
        self.action(file,tr('导入与导出…'),lambda:transfer.Transfer(self).exec(),'Ctrl+Shift+I')
        self.action(file,tr('导出无历史副本…'),lambda:transfer.clean_copy(self))
        self.action(file,tr('文件加密与密码…'),lambda:local_tools.password_dialog(self))
        file.addSeparator()
        self.action(file,tr('打开使用教程'),self.open_tutorial,'F1')
        file.addSeparator()

        # Window shortcuts reuse the existing panel buttons and their enabled state.
        pane=self.panes['text_blocks']
        self.action(self,tr('导出当前项目'),lambda:transfer.Transfer(self,True).exec(),'Ctrl+Shift+E')
        self.action(self,tr('添加图片…'),pane.add_image.click,'Ctrl+Shift+P')
        self.action(self,tr('添加表格…'),pane.add_table.click,'Ctrl+Shift+T')
        self.action(self,tr('复制条例'),lambda:local_tools.duplicate(self),'Ctrl+D')
        self.action(self.file_menu,tr('关闭当前文件'),self.close_document,'Ctrl+W')
        self.action(self.file_menu,tr('退出软件'),self.exit_app,'Alt+F4')
        self.action(self.settings_menu,tr('偏好设置…'),self.open_preferences)
        self.language_menu = self.settings_menu.addMenu(tr('语言 / Language'))
        bind(self.language_menu,'title','语言 / Language')
        self.language_group = QActionGroup(self)
        self.language_actions = {}
        for label,code in [(tr('简体中文'),'zh_CN'),('English','en')]:
            action = QAction(label,self)
            action.setCheckable(True)
            action.setChecked(self.config.get('language') == code)
            action.triggered.connect(lambda checked=False,value=code:self.switch_language(value))
            self.language_group.addAction(action)
            self.language_menu.addAction(action)
            self.language_actions[code] = action
        self.settings_menu.addSeparator()
        self.card_actions=self.settings_menu.addMenu(tr('卡片操作'))
        bind(self.card_actions,'title','卡片操作')
        self.card_actions.aboutToShow.connect(self.populate_card_actions)
        self.undo_action = self.action(self.settings_menu,tr('撤销'),lambda:self.controller.undo(),'Ctrl+Z')
        self.redo_action = self.action(self.settings_menu,tr('重做'),lambda:self.controller.undo(True),'Ctrl+Y|Ctrl+Shift+Z')
        for title,callback,key in [(tr('重命名选中卡片'),self.rename_selected,'F2'),(tr('删除选中卡片'),self.delete_selected,'Delete')]:
            action = QAction(title,self)
            bind(action,'text',title)
            action.setShortcut(QKeySequence(key))
            action.triggered.connect(lambda checked=False,cb=callback:self.safe(cb))
            self.addAction(action)
        self.settings_menu.addSeparator()
        self.action(self.settings_menu,tr('显示 / 隐藏条例栏'),lambda:self.toggle_pane('show_orders'))
        self.action(self.settings_menu,tr('显示 / 隐藏便签栏'),lambda:self.toggle_pane('show_notes'))
        self.action(self.settings_menu,tr('恢复默认布局'),self.reset_layout)
        self.action(self.settings_menu,tr('打开备份 / 恢复目录'),self.open_data_dir)

    def open_preferences(self):
        dialog=SettingsDialog(self)
        try:dialog.exec()
        finally:dialog.deleteLater()

    def populate_card_actions(self):
        menu=self.card_actions
        for child in menu.findChildren(QMenu,options=Qt.FindDirectChildrenOnly):
            child.deleteLater()
        menu.clear()
        group,ident=self.selected_card
        if not self.controller.item(group,ident):
            ident=self.controller.selected if group=='orders' else None
        self.clips.add_menu(menu,group,ident)
        if group=='orders' and ident:
            action=menu.addAction(tr('创建副本')+'\tCtrl+D')
            action.setEnabled(self.network.structuring())
            action.triggered.connect(lambda:self.safe(lambda:local_tools.duplicate(self,ident)))

    def update_desktop_shortcut(self):
        from app.services.desktop_shortcut import supported,ensure_desktop_shortcut
        from app.services.jobs import Job
        if not self.config.get('desktop_shortcut') or not supported() or getattr(self,'_shortcut_job',None):
            return
        job = Job(lambda:ensure_desktop_shortcut(self.config))
        self._shortcut_job = job
        job.signals.finished.connect(self.desktop_shortcut_finished,Qt.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def desktop_shortcut_finished(self,value,error):
        self._shortcut_job = None
        if error is not None:
            self.statusBar().showMessage(tr('无法创建桌面快捷方式：{v0}',v0=error),10000)
        elif value in ('created','updated'):
            from app.services.desktop_shortcut import desktop_shortcut_path
            self.statusBar().showMessage(tr('桌面快捷方式已就绪：{v0}',v0=desktop_shortcut_path()),7000)

    def startup(self):
        if self._startup_handled:
            return
        self._startup_handled = True
        self.update_desktop_shortcut()
        had_recovery = bool(self.safety.candidates())
        recovered = bool(self.offer_recovery()) if had_recovery else False
        # An explicitly requested document retains priority over the previous tab list.
        if self.startup_path:
            if recovered:
                return True
            if not self.safety.candidates():
                return self.open_path(self.startup_path)
            return
        reopened = self.restore_last_tabs()
        if recovered or reopened:
            return True
        if had_recovery:
            return
        if not self.config.get('tutorial_seen'):
            return self.open_tutorial()

    def workspace_snapshot(self,active):
        entries = []
        active_index = 0
        for session in self.sessions:
            if not session.controller.active:
                continue
            if session.store.path:
                entry = dict(kind='file',path=str(session.store.path.resolve()))
            elif session.tutorial_document:
                entry = dict(kind='tutorial',language=session.tutorial_language or self.config.get('language'))
            elif not any(session.controller.data[group] for group in self.panes):
                entry = dict(kind='blank')
            else:
                # Discarding an unsaved document must not restore its discarded content.
                continue
            if session.controller.selected:
                entry['selected'] = session.controller.selected
            if session is active:
                active_index = len(entries)
            entries.append(entry)
        return entries,active_index

    def restore_last_tabs(self):
        if not self.config.get('reopen_tabs'):
            return False
        entries = deepcopy(self.config.get('last_tabs'))
        active = self.config.get('last_active_tab')
        original = self.session
        matches,failures = {},[]
        for index,entry in enumerate(entries):
            kind = entry['kind']
            if kind == 'file':
                if not self.open_path(entry['path'],quiet=True):
                    failures.append(Path(entry['path']).name)
                    continue
            elif kind == 'tutorial':
                if not self.open_tutorial(entry['language']):
                    failures.append(tr('打开使用教程'))
                    continue
            else:
                self.prepare_tab()
                self.controller.load(blank())
                self.session.keep_empty = True
            session = self.session
            matches[index] = session
            selected = entry.get('selected')
            if selected and session.controller.item('orders',selected):
                session.controller.select(selected)
                session.selected_card = ('orders',selected)
        # Recovery may have opened files out of order. Keep one tab per file, then
        # place recovery-only documents after the previous workspace's tab order.
        ordered = list(dict.fromkeys(matches.values()))
        if ordered:
            self.sessions[:] = ordered+[session for session in self.sessions if session not in ordered]
            self.tabs.blockSignals(True)
            while self.tabs.count():
                self.tabs.removeTab(0)
            for _ in self.sessions:
                self.tabs.addTab('')
            self.tabs.setCurrentIndex(self.sessions.index(self.session))
            self.tabs.blockSignals(False)
            self.update_tabs()
            target = matches.get(active) or (original if original.controller.dirty else ordered[0])
            self.tabs.setCurrentIndex(self.sessions.index(target))
            self.render(capture=False)
        if failures:
            self.statusBar().showMessage(tr('部分标签未能重新打开（文件缺失、无效或恢复待处理）：{v0}',v0='、'.join(failures)),15000)
        return bool(ordered)

    def open_tutorial(self,language=None):
        language = language or self.config.get('language')
        try:
            data = self.perform_io(tr('正在打开使用教程…'),lambda:load_tutorial(language))
        except Exception as exc:
            self.error(tr('无法打开使用教程：{v0}',v0=exc))
            return False
        self.prepare_tab()
        self.store = Store()
        self.tutorial_document = True
        self.session.tutorial_language = language
        self.document_label = data['metadata']['name']+'.ofd'
        self.editor_states.clear()
        self.controller.load(data)
        self.selected_card = ('orders',self.controller.selected)
        self.clock.reset()
        self.render()
        owner = self.session
        QTimer.singleShot(0,lambda:self.reset_tutorial_view() if self.session is owner else None)
        self.config.values['tutorial_seen'] = True
        self.safe(self.config.save)
        self.statusBar().showMessage(tr('使用教程已打开；Ctrl+S 保存练习副本，F1 可重新打开。'),7000)
        return True

    def reset_tutorial_view(self):
        if not self.tutorial_document:
            return
        self.editor_states.clear()
        for group,pane in self.panes.items():
            if group == 'orders':
                pane.tree.verticalScrollBar().setValue(0)
            else:
                pane.scroll.verticalScrollBar().setValue(0)
                for card in pane.cards.values():
                    if card.editor:
                        cursor = card.editor.textCursor()
                        cursor.setPosition(0)
                        card.editor.setTextCursor(cursor)
                        card.editor.verticalScrollBar().setValue(0)

    def open_data_dir(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config.root)))

    def toggle_pane(self,key):
        self.config.values[key] = not self.config.get(key)
        self.apply_layout()
        self.config.save()

    def reset_layout(self):
        self.config.values.update(show_orders=True,show_notes=True,sizes=[384,640,256])
        self.apply_layout()
        self.config.save()

    def remember_layout(self,*args):
        if self.config.get('show_orders') and self.config.get('show_notes'):
            self.config.values['sizes'] = self.splitter.sizes()

    def apply_layout(self):
        self.panes['orders'].setVisible(self.config.get('show_orders'))
        self.panes['notes'].setVisible(self.config.get('show_notes'))
        sizes = list(self.config.get('sizes'))
        self.splitter.setSizes(sizes)
        # Hidden panels need a layout pass before all three weights can apply.
        QTimer.singleShot(0,lambda:self.splitter.setSizes(sizes))

    def update_recent(self):
        self.recent_menu.clear()
        for path in self.config.get('recent'):
            self.action(self.recent_menu,path,lambda p=path:self.open_path(p))
        if not self.config.get('recent'):
            self.recent_menu.addAction(tr('暂无记录')).setEnabled(False)

    def perform_io(self,label,action):
        from app.services.jobs import run_job
        if self.io_busy:
            raise DocumentError(tr('正在处理文件，请稍候'))
        self.io_busy = True
        try:
            return run_job(self,label,action)
        finally:
            self.io_busy = False

    def safe(self,callback):
        try:
            return callback()
        except Exception as exc:
            self.error(tr('操作未完成：{v0}',v0=exc))
            return False

    def error(self,text):
        QMessageBox.warning(self,'Order Flow',tr(text))

    def on_change(self,kind):
        if kind in ('structure','orders','text_blocks','notes'):
            groups = set(self.panes) if kind == 'structure' else ({'orders','text_blocks'} if kind == 'orders' else {kind})
            self.pending_groups.update(groups)
            if not self.pending_render:
                self.pending_render = True
                QTimer.singleShot(0,self.render_pending)
        elif kind.startswith(('expand:','color:')):
            operation,group,ident = kind.split(':')
            if operation == 'expand' and group == 'orders':
                pane = self.panes[group]
                item = self.controller.item(group,ident)
                if ident in pane.nodes:
                    pane.nodes[ident].setExpanded(item['expanded'])
                    if ident in pane.cards:
                        pane.cards[ident].arrow.setArrowType(Qt.DownArrow if item['expanded'] else Qt.RightArrow)
                if self.panes['text_blocks'].displayed_order != self.controller.selected:
                    self.capture_editors()
                    self.selected_card = ('orders',self.controller.selected)
                    self.panes['text_blocks'].rebuild()
            else:
                self.capture_editors()
                self.panes[group].replace_card(ident)
            self.refresh_selection()
        elif kind == 'selection':
            if self.panes['text_blocks'].displayed_order != self.controller.selected:
                self.capture_editors()
                self.panes['text_blocks'].rebuild()
            self.refresh_selection()
            self.network.order_position(self.controller.selected)
        self.update_info()

    def render_pending(self):
        if not self.pending_render:
            return
        self.pending_render = False
        self.capture_editors()
        groups,self.pending_groups = self.pending_groups,set()
        for group in groups:
            self.panes[group].rebuild()
        self.panes['orders'].plus.setEnabled(self.controller.active)
        self.refresh_selection()
        self.update_info()

    def clear_other_selections(self,current):
        # Preserve the caret, including in collapsed cards that may be rebuilt later.
        if current.session is not self.session:
            return
        keep=(current.group,current.ident)
        for key,state in self.editor_states.items():
            if key!=keep and len(state)>2 and state[0]!=state[2]:
                self.editor_states[key]=(state[0],state[1],state[0])
        for group in ('text_blocks','notes'):
            for card in self.panes[group].cards.values():
                editor=card.editor
                if card is current or not editor:
                    continue
                cursor=editor.textCursor()
                if cursor.hasSelection():
                    scroll=editor.verticalScrollBar()
                    at=scroll.value()
                    cursor.clearSelection()
                    editor.setTextCursor(cursor)
                    scroll.setValue(at)

    def capture_editors(self):
        for group in ('text_blocks','notes'):
            for card in self.panes[group].cards.values():
                if card.editor:
                    self.editor_states[(card.group,card.ident)] = (card.editor.textCursor().position(),card.editor.verticalScrollBar().value(),card.editor.textCursor().anchor())

    def render(self,capture=True):
        self.pending_render = False
        self.pending_groups.clear()
        if capture:
            self.capture_editors()
        for pane in self.panes.values():
            pane.rebuild()
        self.panes['orders'].plus.setEnabled(self.controller.active)
        self.refresh_selection()
        self.update_info()
        self.network.refresh_cards()

    def keyPressEvent(self,event):
        if self.clips.key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def refresh_selection(self):
        # A newly built card already has its initial style.
        current = {self.selected_card, ('orders',self.controller.selected)}
        if self.selected_card[1] in self.session.marked:
            current.update((self.selected_card[0],x) for x in self.session.marked)
        else:
            self.session.marked.clear()
        cut=self.clips.cut_ids if self.clips.source is self.session else set()
        for group,ident in (self._highlighted ^ current) | (self._cut_highlighted ^ cut):
            card = self.panes[group].cards.get(ident)
            if card:
                card.repaint_style()
        self._cut_highlighted=cut
        self._highlighted = current

    def switch_language(self,value,persist=True,rebuild=True):
        for session in list(self._parked_views):
            self.discard_view(session)
        self.commit()
        self.config.values['language'] = value
        set_language(value)
        for code,action in self.language_actions.items():
            action.setChecked(code == value)
        if rebuild:self.render()
        retranslate(self)
        self.update_info()
        self.network.refresh()
        if self.network.dialog:self.network.dialog.retranslate_ui()
        if persist:
            self.config.save()

    def apply_theme(self,rebuild=True):
        for session in list(self._parked_views):
            self.discard_view(session)
        QApplication.instance().setPalette(widget_palette(self.config))
        QApplication.instance().setStyleSheet(stylesheet(self.config))
        p = palette(self.config)
        for pane in self.panes.values():
            pane.apply_theme()
        self.top.setStyleSheet('')
        retranslate(self)
        for code,action in getattr(self,'language_actions',{}).items():
            action.setChecked(code == self.config.get('language'))
        self.panes['orders'].setVisible(self.config.get('show_orders'))
        self.panes['notes'].setVisible(self.config.get('show_notes'))
        if rebuild:
            self.render()

    def update_info(self):
        meta = self.controller.data['metadata']
        name = self.store.path.name if self.store.path else (self.document_label or tr('未命名.ofd'))
        if not self.controller.active:
            name = tr('未打开文档')
        dirty = ' *' if self.controller.dirty else ''
        saved = meta.get('saved_at')
        saved_text = saved.astimezone().strftime('%Y/%m/%d %H:%M:%S') if saved else tr('尚未保存')
        elided = self.info.fontMetrics().elidedText(name+dirty,Qt.ElideMiddle,max(120,self.info.width()-75))
        seconds = self.session.network_seconds if self.network.guest() else meta['editing_seconds']
        self.info.setText(tr('文件名称：{v0}\n保存日期：{v1}\n编写时长：{v2}',v0=elided, v1=saved_text, v2=duration(seconds)))
        self.info.setToolTip(str(self.store.path or name))
        lock=tr('已加密')+' · ' if self.store.secret else ''
        self.setWindowTitle(f'{lock}{name}{dirty} — Order Flow')
        self.undo_action.setEnabled(self.controller.history.index > 0)
        self.redo_action.setEnabled(self.controller.history.index < len(self.controller.history.entries))
        self.update_tabs(bool(dirty))

    def resizeEvent(self,event):
        if hasattr(self,'brand'):
            self.brand.setVisible(self.width() >= 1000)
        super().resizeEvent(event)

    def add_card(self,group,source=None):
        if not self.network.structuring():
            self.network.notice('结构调整需要房主或管理员权限，并等待当前修改同步完成。');return
        if not self.controller.active:
            return
        if group == 'orders':
            parent,after = source,None
        elif group == 'text_blocks':
            parent,after = self.controller.selected,source
        else:
            parent,after = None,source
        key = {'orders':'order_name','text_blocks':'text_name','notes':'note_name'}[group]
        ident = self.controller.add(group,parent,after,tr(self.config.get(key)),self.config.get('expanded'))
        self.selected_card = (group,ident)
        owner = self.session
        QTimer.singleShot(20,lambda:self.rename_card(group,ident) if self.session is owner else None)

    def rename_card(self,group,ident):
        pane=self.panes[group]
        card=pane.ensure_order(ident) if group=='orders' else pane.cards.get(ident)
        if card:
            if group=='orders':pane.tree.scrollToItem(pane.nodes[ident])
            card.rename()

    def rename_selected(self):
        if isinstance(QApplication.focusWidget(),(QPlainTextEdit,QLineEdit)):
            return
        group,ident = self.selected_card
        if not ident and self.controller.selected:
            group,ident = 'orders',self.controller.selected
        self.rename_card(group,ident)

    def delete_selected(self):
        if isinstance(QApplication.focusWidget(),(QPlainTextEdit,QLineEdit)):
            # QAction must not eat Delete while editing; forward a normal Delete event.
            from PySide6.QtGui import QKeyEvent
            widget = QApplication.focusWidget()
            QApplication.sendEvent(widget,QKeyEvent(QEvent.KeyPress,Qt.Key_Delete,Qt.NoModifier))
            return
        group,ident = self.selected_card
        if ident and ident in self.session.marked and len(self.session.marked)>1:
            self.clips.run(lambda:self.clips.delete_many(group,self.session.marked.copy()))
        elif ident:
            self.delete_card(group,ident)

    def delete_card(self,group,ident,require_confirmation=False):
        if not self.network.structuring():
            self.network.notice('结构调整需要房主或管理员权限，并等待当前修改同步完成。');return
        item = self.controller.item(group,ident)
        if not item:
            return
        descendants = self.controller.descendants(ident) if group == 'orders' else set()
        blocks = sum(x['order_id'] in descendants|{ident} for x in self.controller.data['text_blocks']) if group == 'orders' else 0
        mandatory = bool(descendants or blocks) if group == 'orders' else bool(item.get('content'))
        confirm = require_confirmation or mandatory or self.config.get('confirm_empty') or (self.config.get('confirm_delete') and group == 'orders')
        if confirm:
            details = tr('\n后代条例：{v0}；关联文本：{v1}',v0=len(descendants), v1=blocks) if group == 'orders' else ''
            answer = QMessageBox.question(self,tr('确认删除'),tr('删除“{v0}”？{v1}\n可以通过撤销恢复。',v0=item['name'], v1=details),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self.controller.delete(group,ident)
        if self.selected_card == (group,ident):
            self.selected_card = ('orders',self.controller.selected)

    def card_menu(self,group,ident,point):
        if self.selected_card[0]!=group or ident not in self.session.marked:
            self.session.marked.clear()
        self.selected_card=(group,ident)
        self.refresh_selection()
        item = self.controller.item(group,ident)
        menu = QMenu(self)
        self.clips.add_menu(menu,group,ident)
        menu.addSeparator()
        if len(self.session.marked)>1:
            menu.addAction(tr('删除所选卡片'),lambda:self.clips.run(lambda:self.clips.delete_many(group,self.session.marked.copy()))).setEnabled(self.network.structuring())
            menu.exec(point);menu.deleteLater();return
        self.action(menu,tr('重命名'),lambda:self.rename_card(group,ident)).setEnabled(self.network.editing())
        if not self.network.structuring():
            menu.exec(point);menu.deleteLater();return
        self.action(menu,tr('添加子条例') if group == 'orders' else tr('在下方插入便签') if group=='notes' else tr('在下方插入文本框'),lambda:self.add_card(group,ident))
        if group == 'orders':
            self.action(menu,tr('创建副本'),lambda:local_tools.duplicate(self,ident))
            self.action(menu,tr('添加同级条例'),lambda:self.add_sibling(ident))
        siblings = self.controller.siblings(group,ident)
        index = next(i for i,x in enumerate(siblings) if x['id'] == ident)
        moves=menu.addMenu(tr('层级与排序' if group=='orders' else '排序'))
        self.action(moves,tr('上移'),lambda:self.controller.move_step(group,ident,-1)).setEnabled(index > 0)
        self.action(moves,tr('下移'),lambda:self.controller.move_step(group,ident,1)).setEnabled(index < len(siblings)-1)
        if group == 'orders':
            parent = self.controller.item('orders',item.get('parent_id'))
            self.action(moves,tr('提升层级'),lambda:self.controller.reparent(ident,parent.get('parent_id'),parent['id'])).setEnabled(parent is not None)
            self.action(moves,tr('降低层级'),lambda:self.controller.reparent(ident,siblings[index-1]['id'])).setEnabled(index > 0)
            self.action(moves,tr('移动到指定父条例…'),lambda:self.choose_parent(ident))
            self.action(moves,tr('移动到根级'),lambda:self.controller.reparent(ident,None)).setEnabled(parent is not None)
        menu.addSeparator()
        colors = menu.addMenu(tr('设置颜色'))
        for label,color in zip([tr('蓝'),tr('青'),tr('绿'),tr('黄'),tr('橙'),tr('红'),tr('紫'),tr('灰')],COLORS):
            self.action(colors,label,lambda c=color:self.set_card_color(group,ident,c))
        self.action(colors,tr('自定义…'),lambda:self.choose_card_color(group,ident))
        self.action(menu,tr('恢复默认颜色'),lambda:self.set_card_color(group,ident,None))
        menu.addSeparator()
        self.action(menu,tr('删除'),lambda:self.delete_card(group,ident))
        menu.exec(point)
        menu.deleteLater()

    def add_sibling(self,ident):
        parent = self.controller.item('orders',ident).get('parent_id')
        new_id = self.controller.add('orders',parent,ident,tr(self.config.get('order_name')),self.config.get('expanded'))
        self.selected_card = ('orders',new_id)
        owner = self.session
        QTimer.singleShot(20,lambda:self.rename_card('orders',new_id) if self.session is owner else None)

    def set_card_color(self,group,ident,color):
        if not self.network.structuring():return
        session=self.session
        def apply():
            if self.session is not session or not self.network.structuring(session):return
            self.controller.update(group,ident,'color',color)
            if self.network.bound(session):self.network.release_later(session,group,ident)
        if self.network.bound(session):self.network.request_lock((group,ident),apply)
        else:apply()

    def choose_card_color(self,group,ident):
        item = self.controller.item(group,ident)
        color = QColorDialog.getColor(QColor(item.get('color',palette(self.config)['card'])),self,tr('卡片颜色'),options=QColorDialog.DontUseNativeDialog)
        if color.isValid():
            self.set_card_color(group,ident,color.name())

    def choose_parent(self,ident):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('选择目标父条例'))
        dialog.resize(420,480)
        layout = QVBoxLayout(dialog)
        tree = QTreeWidget()
        tree.setHeaderLabel(tr('合法目标（重名条例按层级显示）'))
        root = QTreeWidgetItem([tr('根级')])
        root.setData(0,Qt.UserRole,None)
        tree.addTopLevelItem(root)
        excluded = self.controller.descendants(ident)|{ident}
        nodes = {}
        for item in self.controller.data['orders']:
            if item['id'] not in excluded:
                node = QTreeWidgetItem([item['name']])
                node.setToolTip(0,item['id'])
                node.setData(0,Qt.UserRole,item['id'])
                nodes[item['id']] = node
        for item in self.controller.data['orders']:
            if item['id'] in nodes:
                nodes.get(item.get('parent_id'),root).addChild(nodes[item['id']])
        tree.expandAll()
        tree.setCurrentItem(root)
        layout.addWidget(tree)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted and tree.currentItem():
            self.controller.reparent(ident,tree.currentItem().data(0,Qt.UserRole))

    def commit(self):
        for card in list(self.panes['text_blocks'].cards.values()):
            if hasattr(card,'grid') and card.grid.cell_editor:
                card.grid.finish_cell()
        widget = QApplication.focusWidget()
        if isinstance(widget,QLineEdit):
            widget.clearFocus()
        self.controller.history.barrier()
        self.record_time()

    def maybe_save(self):
        self.commit()
        if not self.controller.dirty:
            return True
        history=self.controller.history
        moved=any(e.get('move_source') is False for e in history.entries[:history.index])
        message=tr('当前文档有未保存修改。是否保存？')
        if moved:message+='\n'+tr('此标签接收过跨项目移动。放弃更改不会自动还原来源，请先确认已保留所需内容。')
        answer = QMessageBox.question(self,tr('未保存修改'),message,
            QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        if answer == QMessageBox.Cancel:
            return False
        if answer == QMessageBox.Save:
            return self.save()
        return True

    def clear_recovery(self):
        self.safe(lambda:self.safety.clear(self.session.recovery_key))

    def new(self):
        self.prepare_tab()
        self.statusBar().clearMessage()
        self.controller.load(blank())
        self.selected_card = ('orders',None)
        self.render(capture=False)
        return True

    def open_dialog(self):
        try:
            start = dialog_directory(self.store.path)
        except OSError:
            start = Path.home()
        path = project_files.choose(self,tr('打开 Order Flow 文档'),start)
        return self.open_path(path) if path else False

    def open_path(self,path,quiet=False):
        while True:
            try:
                return self._open_path(path,quiet)
            except OSError as exc:
                if quiet:return False
                if not access_denied(exc):
                    self.error(tr('无法打开文件：{v0}',v0=exc))
                    return False
                choice = project_files.access_prompt(self,path,exc,False)
                if choice=='other':
                    path = project_files.choose(self,tr('打开 Order Flow 文档'),Path.home())
                    if not path:return False
                elif choice!='retry':return False

    def _open_path(self,path,quiet):
        if Path(path).suffix.lower() != '.ofd':
            if not quiet:
                self.error(tr('请选择 .ofd 项目文件；TOML 配置不能作为项目打开。'))
            return False
        tutorial_language = bundled_tutorial_language(path)
        if tutorial_language:
            return self.open_tutorial(tutorial_language)
        for index,session in enumerate(self.sessions):
            if session.store.path and Path(path).resolve() == session.store.path.resolve():
                self.tabs.setCurrentIndex(index)
                return True
        # Validate before creating a tab; failures leave all sessions untouched.
        candidate = Store()
        try:
            password=None
            with Path(path).open('rb') as f:
                if f.read(len(MAGIC))==MAGIC:
                    if quiet:return False
                    password,ok=QInputDialog.getText(self,'Order Flow',tr('输入文件密码'),QLineEdit.Password)
                    if not ok:return False
            data = self.perform_io(tr('正在打开并验证文档…'),lambda:candidate.open(path,password))
        except OSError:
            raise
        except Exception as exc:
            if not quiet:
                self.error(tr('无法打开文件：{v0}',v0=exc))
            return False
        document_id = data['metadata']['document_id']
        owned = {session.recovery_key for session in self.sessions}
        pending = []
        for record in self.safety.candidates():
            if record.stem in owned:
                continue
            try:
                recovered,_,payload = self.safety.read_recovery(record,secret=candidate.secret)
                matches = (Path(payload['path']).resolve() == Path(path).resolve() if payload.get('path')
                           else recovered['metadata']['document_id'] == document_id)
                if matches:
                    pending.append(record)
            except Exception:
                continue
        if pending:
            if quiet:
                return False
            if self.offer_recovery(pending):
                return True
            if any(record.exists() for record in pending):
                return False
        # Reparse if the target changed while recovery was being resolved.
        if fingerprint(path) != candidate.signature:
            try:
                data = self.perform_io(tr('正在重新读取文档…'),lambda:candidate.open(path))
            except Exception as exc:
                if not quiet:
                    self.error(tr('无法打开文件：{v0}',v0=exc))
                return False
        self.prepare_tab()
        self.store = candidate
        self.tutorial_document = False
        self.document_label = None
        self.editor_states.clear()
        self.controller.load(data)
        self.selected_card = ('orders',self.controller.selected)
        self.clock.reset()
        self.safe(lambda:self.config.recent(candidate.path))
        if local_tools.legacy_file(candidate.path):
            self.statusBar().showMessage(local_tools.L('旧版项目。首次覆盖前将在同目录保留 .v1.ofd 明文原件。','Legacy project. First upgrade preserves an unencrypted .v1.ofd beside it.'),12000)
        elif in_application_directory(candidate.path):
            self.statusBar().showMessage(tr('此文件位于软件目录内；删除软件前，请另存到文档目录或其他位置。'),10000)
        return True

    def save(self,save_as=False,force=False):
        while True:
            result = self._save_once(save_as,force)
            if result=='other':
                save_as,force = True,False
            elif result=='retry':
                force = False
            else:
                return result

    def _save_once(self,save_as,force):
        if self.network.guest():
            return self.network.save_copy()
        if not self.controller.active:
            return False
        self.commit()
        save_as = bool(save_as or self.tutorial_document or (self.store.path and self.store.path.suffix.lower() != '.ofd'))
        path = None
        if save_as or not self.store.path:
            name = self.store.path.with_suffix('.ofd').name if self.store.path else (tr('教程练习.ofd') if self.tutorial_document else (self.document_label or tr('未命名.ofd')))
            if save_as and self.store.path:
                name = Path(name).stem + local_tools.L(' - 副本.ofd',' - Copy.ofd')
            try:
                suggested = suggested_output(name,self.store.path)
            except OSError as exc:
                self.error(tr('无法准备默认保存目录：{v0}',v0=exc))
                return False
            path = project_files.choose(self,tr('另存为') if save_as else tr('保存文档'),suggested,True)
            if not path:
                return False
            if not Path(path).suffix:
                path += '.ofd'
            elif Path(path).suffix.lower() != '.ofd':
                self.error(tr('项目文件请使用 .ofd 扩展名；TOML 配置请通过导出保存。'))
                return False
            if bundled_tutorial_language(path):
                self.error(tr('请将练习保存到其他位置，内置教程不可覆盖。'))
                return False
            if save_as and self.store.path and Path(path).resolve() == self.store.path.resolve():
                self.error(tr('另存为请选择不同路径，以保留原文件。'))
                return False
        if bundled_tutorial_language(self.store.path):
            self.error(tr('请将练习保存到其他位置，内置教程不可覆盖。'))
            return False
        target = Path(path).resolve() if path else self.store.path
        if target and any(other is not self.session and other.store.path and
                          other.store.path.resolve() == target.resolve() for other in self.sessions):
            self.error(tr('此文件已在其他标签页打开，请选择其他路径。'))
            return False
        writer=self.store
        if save_as and self.store.history:
            answer=QMessageBox.question(self,tr('版本历史'),
                local_tools.L('新文件是否保留全部历史？其中可能含有已删除的信息。','Include all versions in the new file? They may contain deleted information.'),
                QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel,QMessageBox.No)
            if answer==QMessageBox.Cancel:return False
            if answer==QMessageBox.No:
                writer=Store()
                writer.secret=self.store.secret
        try:
            data = self.perform_io(tr('正在验证并原子保存文档…'),lambda:writer.save(clone(self.controller.data),path,save_as,force,self.safety.backup))
            self.store=writer
        except ConflictError:
            if path:
                self.error(local_tools.L('目标文件在保存期间已更改。请检查文件后重新选择。','The destination changed during saving. Check it before choosing again.'))
                return False
            box = QMessageBox(self)
            box.setWindowTitle(tr('文件外部冲突'))
            box.setText(tr('原文件已被修改、删除或替换。请选择处理方式。'))
            reload_button = box.addButton(tr('重新加载（丢弃当前修改）'),QMessageBox.DestructiveRole)
            as_button = box.addButton(tr('另存为'),QMessageBox.ActionRole)
            overwrite_button = box.addButton(tr('明确覆盖'),QMessageBox.DestructiveRole)
            box.addButton(tr('取消'),QMessageBox.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked == reload_button:
                try:
                    new_store = Store()
                    new_store.secret=self.store.secret
                    reloaded = new_store.open(self.store.path)
                    self.store = new_store
                    self.controller.load(reloaded)
                    self.clear_recovery()
                except Exception as exc:
                    self.error(tr('重新加载失败：{v0}',v0=exc))
                # A reloaded file is not a successful save; pending-close must stop.
                return False
            if clicked == as_button:
                return self.save(True)
            if clicked == overwrite_button:
                return self.save(False,True)
            return False
        except Exception as exc:
            if access_denied(exc):
                choice = project_files.access_prompt(self,target,exc,True)
                return False if choice=='cancel' else choice
            self.error(tr('保存失败，内存修改已保留：{v0}',v0=exc))
            return False
        self.tutorial_document = False
        self.document_label = None
        self.controller.data = data
        self.controller.saved = clone(data)
        self.clear_recovery()
        self.safe(lambda:self.config.recent(self.store.path))
        self.update_info()
        self.network.save_completed(self.session)
        if self.store.legacy_copy:
            self.statusBar().showMessage(local_tools.L('旧格式副本已保留：','Legacy copy saved: ')+str(self.store.legacy_copy),12000)
        else:self.statusBar().showMessage(tr('已保存')+'  '+str(self.store.path),5000)
        return True

    def export_markdown(self,profile=False,options=None):
        if not self.network.can_export():
            self.network.notice('房主未允许下载或导出副本。');return False
        if not self.controller.active:
            return False
        self.commit()
        label = self.store.path or Path(self.document_label or self.controller.data['metadata']['name'])
        try:
            suggested = suggested_output(label.with_suffix('.md').name,self.store.path)
        except OSError as exc:
            self.error(tr('无法准备默认保存目录：{v0}',v0=exc))
            return False
        path,_ = QFileDialog.getSaveFileName(self,tr('导出 Markdown'),str(suggested),
            'Markdown (*.md)',options=QFileDialog.DontUseNativeDialog)
        if not path:
            return False
        if bundled_tutorial_language(path) or any(session.store.path and
                session.store.path.resolve() == Path(path).resolve() for session in self.sessions):
            self.error(tr('不能覆盖已打开的源文档或内置教程，请选择其他路径。'))
            return False
        if not path.lower().endswith('.md'):
            path += '.md'
        target = Path(path)
        if bundled_tutorial_language(target) or any(session.store.path and
                session.store.path.resolve() == target.resolve() for session in self.sessions):
            self.error(tr('不能覆盖已打开的源文档或内置教程，请选择其他路径。'))
            return False
        snapshot = transfer.exchange_export(self.network.export_snapshot(),'md',**(options or {}))
        title = self.store.path.stem if self.store.path else (Path(self.document_label).stem if self.document_label else snapshot['metadata']['name'])
        notes_title = tr('便签')
        try:
            self.perform_io(tr('正在导出 Markdown…'),
                lambda:write_markdown(target,(render_profile if profile else render_markdown)(snapshot,title,notes_title)))
        except Exception as exc:
            self.error(tr('Markdown 导出失败：{v0}',v0=exc))
            return False
        self.statusBar().showMessage(tr('Markdown 已导出；源文档的保存状态不变。'),5000)
        return True

    def export_config(self,options=None):
        if not self.network.can_export():
            self.network.notice('房主未允许下载或导出副本。');return False
        if not self.controller.active:
            return False
        self.commit()
        label = self.store.path or Path(self.document_label or self.controller.data['metadata']['name'])
        try:
            suggested = suggested_output(label.stem+'.toml',self.store.path)
        except OSError as exc:
            self.error(tr('无法准备默认保存目录：{v0}',v0=exc))
            return False
        path,_ = QFileDialog.getSaveFileName(self,tr('导出 TOML 配置'),str(suggested),
            'TOML (*.toml)',options=QFileDialog.DontUseNativeDialog)
        if not path:
            return False
        if bundled_tutorial_language(path) or any(session.store.path and
                session.store.path.resolve() == Path(path).resolve() for session in self.sessions):
            self.error(tr('不能覆盖已打开的源文档或内置教程，请选择其他路径。'))
            return False
        if not path.lower().endswith('.toml'):
            path += '.toml'
        target = Path(path)
        if bundled_tutorial_language(target) or any(session.store.path and
                session.store.path.resolve() == target.resolve() for session in self.sessions):
            self.error(tr('不能覆盖已打开的源文档或内置教程，请选择其他路径。'))
            return False
        snapshot = transfer.exchange_export(self.network.export_snapshot(),'toml',**(options or {}))
        try:
            self.perform_io(tr('正在导出 TOML 配置…'),
                lambda:write_config(target,render_config(snapshot)))
        except Exception as exc:
            self.error(tr('TOML 配置导出失败：{v0}',v0=exc))
            return False
        self.statusBar().showMessage(tr('TOML 配置已导出；源文档的保存状态不变。'),5000)
        return True

    def close_document(self):
        return self.close_tab(self.sessions.index(self.session))

    def record_time(self,active=None):
        if active is None:
            foreground = QApplication.activeWindow()
            owned_dialog = foreground is not None and self.isAncestorOf(foreground)
            active = (self.isActiveWindow() or owned_dialog) and not self.isMinimized() and self.controller.active
        seconds = self.clock.tick(active and self.isVisible())
        if self.controller.active:
            if self.network.guest():self.session.network_seconds += seconds
            else:self.controller.data['metadata']['editing_seconds'] += seconds

    def application_state(self,state):
        self.record_time(state == Qt.ApplicationActive and not self.isMinimized() and self.controller.active)

    def changeEvent(self,event):
        if event.type() in (QEvent.WindowStateChange,QEvent.ActivationChange) and hasattr(self,'clock'):
            self.record_time()
        super().changeEvent(event)

    def tick(self):
        if self.io_busy or getattr(self,"closing_documents",False):
            return
        self.record_time()
        self.update_info()
        current = time.monotonic()
        for session in list(self.sessions):
            controller,store = session.controller,session.store
            if (session.network_role is None and self.config.get('autosave')
                    and current-session.last_autosave >= self.config.get('autosave_minutes')*60):
                session.last_autosave = current
                if controller.active and controller.dirty and store.path and not session.tutorial_document:
                    try:
                        snapshot = clone(controller.data)
                        data = self.perform_io(tr('正在验证并原子保存文档…'),
                            lambda:store.save(snapshot,backup=self.safety.backup))
                        controller.data = data
                        controller.saved = clone(data)
                        self.network.save_completed(session)
                        self.safety.clear(session.recovery_key)
                    except Exception as exc:
                        if access_denied(exc):
                            self.statusBar().showMessage(store.path.name+'  '+local_tools.L(
                                '自动保存受阻，修改仍在内存中。请切到该标签页，按 Ctrl+Shift+S 另存为。',
                                'Autosave blocked. Edits remain in memory. Switch to this tab and press Ctrl+Shift+S to save as.'),15000)
                        else:
                            self.statusBar().showMessage(tr('保存失败，内存修改已保留：{v0}',v0=exc),10000)
            if self.config.get('recovery') and current-session.last_recovery >= self.config.get('recovery_seconds'):
                session.last_recovery = current
                if controller.active and controller.dirty:
                    try:
                        draft=(self.network.draft if session is self.network.session else getattr(session,'network_draft',None))
                        self.safety.write_recovery(draft or controller.data,store,session.recovery_key)
                        session.recovery_error = False
                    except Exception as exc:
                        if not session.recovery_error:
                            self.statusBar().showMessage(tr('恢复记录写入失败：{v0}',v0=exc),10000)
                        session.recovery_error = True
        self.update_info()

    def offer_recovery(self,paths=None):
        # Keep all unchosen candidates for the next start.
        restored = False
        for path in (self.safety.candidates() if paths is None else paths):
            try:
                try:
                    data,syntax,payload = self.safety.read_recovery(path)
                except Locked:
                    password,ok=QInputDialog.getText(self,'Order Flow',tr('输入密码恢复加密草稿'),QLineEdit.Password)
                    if not ok:continue
                    data,syntax,payload=self.safety.read_recovery(path,password)
            except Exception as exc:
                self.error(tr('恢复文件损坏，已保留以便检查：{v0}\n{v1}',v0=path.name, v1=exc))
                continue
            while True:
                box = QMessageBox(self)
                box.setWindowTitle(tr('检测到未保存的编辑'))
                box.setText(tr('文档：{v0}\n记录时间：{v1}',v0=data['metadata']['name'],v1=payload.get('recovered_at',tr('未知'))))
                restore = box.addButton(tr('恢复编辑'),QMessageBox.AcceptRole)
                info = box.addButton(tr('查看恢复信息'),QMessageBox.ActionRole)
                discard = box.addButton(tr('放弃恢复'),QMessageBox.DestructiveRole)
                box.addButton(tr('稍后处理'),QMessageBox.RejectRole)
                box.exec()
                if box.clickedButton() == info:
                    QMessageBox.information(self,tr('恢复信息'),tr('原路径：{v0}\n条例：{v1}\n文本：{v2}\n便签：{v3}\n恢复文件：{v4}',v0=payload.get('path') or tr('未命名'),v1=len(data['orders']),v2=len(data['text_blocks']),v3=len(data['notes']),v4=path))
                    continue
                if box.clickedButton() == restore:
                    self.prepare_tab()
                    self.session.recovery_key = path.stem
                    self.tutorial_document = False
                    self.document_label = None
                    self.controller.load(data)
                    self.controller.saved = blank()
                    self.controller.force_dirty = True
                    self.store = Store()
                    self.store.syntax = syntax
                    self.store.secret=payload.get('_secret')
                    self.store.history=payload.get('_history',[])
                    target = Path(payload['path']) if payload.get('path') else None
                    if target and any(other is not self.session and other.store.path and other.store.path.resolve() == target.resolve() for other in self.sessions):
                        self.document_label = target.name
                        target = None
                    self.store.path = target
                    self.store.signature = payload.get('signature')
                    self.selected_card = ('orders',self.controller.selected)
                    self.update_info()
                    restored = True
                    break
                if box.clickedButton() == discard:
                    if QMessageBox.question(self,tr('放弃恢复'),tr('确定删除这份未保存的恢复记录？'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No) == QMessageBox.Yes:
                        path.unlink()
                break
        return restored

    def choose_close_behavior(self):
        box=QMessageBox(self)
        box.setWindowTitle('Order Flow')
        box.setText(tr('点击窗口 × 时怎么做？'))
        box.setInformativeText(tr('收至托盘后，软件会在后台运行，联机会话保持连接。点击托盘图标恢复窗口，右键可退出。')
                               + '\n\n' + tr('将记住你的选择。可在「设置 → 偏好设置 → 保存」中更改。'))
        tray=box.addButton(tr('收至托盘'),QMessageBox.AcceptRole)
        quit_button=box.addButton(tr('直接退出'),QMessageBox.ActionRole)
        cancel=box.addButton(tr('取消'),QMessageBox.RejectRole)
        box.setDefaultButton(tray)
        box.setEscapeButton(cancel)
        box.exec()
        clicked=box.clickedButton()
        if clicked is tray:return 'tray'
        if clicked is quit_button:return 'quit'
        return 'cancel'

    def hide_in_tray(self):
        if not self.config.get('close_to_tray') or not QSystemTrayIcon.isSystemTrayAvailable():
            return False
        if self.tray is None:
            icon=self.windowIcon()
            if icon.isNull():
                icon=self.style().standardIcon(QStyle.SP_ComputerIcon)
            if icon.isNull():
                return False
            self.tray=QSystemTrayIcon(icon,self)
            self.tray.setToolTip('Order Flow')
            menu=QMenu(self)
            self.action(menu,tr('恢复窗口'),self.restore_from_tray)
            menu.addSeparator()
            self.action(menu,tr('退出软件'),self.exit_app)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.tray_activated)
        self.tray.show()
        if not self.tray.isVisible():
            return False
        if not self.config.get('tray_choice_seen'):
            choice=self.choose_close_behavior()
            if choice!='tray':
                self.tray.hide()
                if choice=='cancel':
                    return True  # Keep the main window open and ignore the close event.
            self.config.values.update(tray_choice_seen=True,close_to_tray=choice=='tray')
            self.safe(self.config.save)
            if choice=='quit':
                return False  # Continue through the normal unsaved-document checks.
        self.commit()
        self.network_peek.cancel()
        self.record_time(False)
        self.hide()
        return True

    def tray_activated(self,reason):
        if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick):
            self.restore_from_tray()

    def restore_from_tray(self):
        if self.tray:
            self.tray.hide()
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def exit_app(self):
        # Restore first so the save prompt and a cancelled exit are always visible.
        if not self.isVisible() or self.isMinimized():
            self.restore_from_tray()
        self.exiting=True
        try:
            return self.close()
        finally:
            self.exiting=False

    def closeEvent(self,event):
        if not self.exiting and self.isVisible() and not QApplication.instance().isSavingSession() and self.hide_in_tray():
            event.ignore()
            return
        original = self.session
        self.closing_documents = True
        try:
            for session in list(self.sessions):
                self.tabs.setCurrentIndex(self.sessions.index(session))
                if not self.maybe_save():
                    self.tabs.setCurrentIndex(self.sessions.index(original))
                    event.ignore()
                    return
        finally:
            self.closing_documents = False
        # Only commit the new workspace after every Save/Discard/Cancel decision.
        previous_workspace = (deepcopy(self.config.get('last_tabs')),self.config.get('last_active_tab'))
        entries,active_index = self.workspace_snapshot(original)
        self.config.values['last_tabs'] = entries
        self.config.values['last_active_tab'] = active_index
        # Save configuration before removing the safety record.
        self.config.values['geometry'] = bytes(self.saveGeometry().toBase64()).decode()
        sizes = self.splitter.sizes()
        if self.config.get('show_orders') and self.config.get('show_notes'):
            self.config.values['sizes'] = sizes
        try:
            self.config.save()
        except Exception as exc:
            self.config.values['last_tabs'],self.config.values['last_active_tab'] = previous_workspace
            self.tabs.setCurrentIndex(self.sessions.index(original))
            self.error(tr('窗口设置保存失败：{v0}',v0=exc))
            event.ignore()
            return
        for session in self.sessions:
            self.safe(lambda key=session.recovery_key:self.safety.clear(key))
        self.record_time(False)
        if self.tray:
            self.tray.hide()
        self.network.stop()
        self.timer.stop()
        event.accept()
