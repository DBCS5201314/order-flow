from app.services.file_locations import dialog_directory
from copy import deepcopy
from PySide6.QtCore import Signal, Qt, QEvent, QTimer, QCoreApplication, QSignalBlocker
from PySide6.QtGui import QColor, QFont, QPixmap, QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTabWidget,QWidget,QFormLayout,
    QComboBox,QSpinBox,QCheckBox,QLineEdit,QPushButton,QDialogButtonBox,QColorDialog,QFontComboBox,
    QLabel,QScrollArea,QFileDialog)
from app.services.config import DEFAULTS
from app.themes.palette import PRESETS, LABELS, palette, panel_colors
from app.services.i18n import tr, bind, retranslate, set_language, EN


SHORTCUT_GROUPS = (
    ('文件与标签页', (
        ('Ctrl+N', '在新标签页新建项目'),
        ('Ctrl+O', '打开 .ofd 项目'),
        ('Ctrl+S', '保存当前项目'),
        ('Ctrl+Shift+S', '另存为新文件'),
        ('Ctrl+Shift+I', '打开导入与导出，预选导入为新项目'),
        ('Ctrl+Shift+E', '打开导出窗口，默认选择 Markdown，可切换到 TOML'),
        ('Ctrl+W', '关闭当前标签页'),
        ('Alt+F4', '退出软件。窗口 × 则按托盘设置处理'),
    )),
    ('条例与卡片', (
        ('Ctrl+Shift+P', '在当前条例下添加图片（离线）'),
        ('Ctrl+Shift+T', '添加表格（联机时限房主和管理员）'),
        ('Ctrl+C', '单击标题后复制整张卡片。条例连同子项一起复制，可跨标签粘贴'),
        ('Ctrl+X', '标记剪切，粘贴成功后才移动。跨标签移动后请保存两个项目'),
        ('Ctrl+V', '在目标条例后粘贴为同级。也可粘贴文本、图片或表格'),
        ('Ctrl+Shift+V', '粘贴为选中条例的子级'),
        ('Ctrl+A', '全选当前栏可见卡片'),
        ('Ctrl / Shift', '单击标题多选或连续选择，Esc 取消剪切和多选'),
        ('Ctrl+Z', '撤销跨标签移动时，请保留两边标签并先撤销之后的修改'),
        ('Ctrl+D', '同级复制当前条例，自动编号，包含子条例和全部卡片'),
        ('F2', '重命名选中的卡片（先离开文字输入框）'),
        ('Enter', '确认重命名'),
        ('Esc', '取消重命名或拖动'),
        ('Delete', '删除选中卡片。在输入框中仅删除文字'),
    )),
    ('图片预览', (
        ('+ / -', '缩放图片，也可滚动鼠标滚轮，按住左键拖动查看细节'),
        ('0 / 1', '适应窗口 / 原图 100%。双击图片可切换'),
        ('F11 / Esc', '切换全屏 / 退出全屏或关闭预览'),
    )),
    ('文字与表格', (
        ('Ctrl+Z', '撤销'),
        ('Ctrl+Y / Ctrl+Shift+Z', '重做'),
        ('Ctrl+C / Ctrl+X', '复制 / 剪切选中文字'),
        ('F2 / Enter', '表格内编辑单元格，Enter 确认，Esc 取消'),
        ('Tab / Shift+Tab', '编辑时确认并移到右侧或左侧单元格'),
        ('Alt+Enter', '在单元格内换行'),
        ('Delete', '在表格中清空选区，保留行列'),
        ('Ctrl+V', '粘贴文字。在表格编辑器中可从选中单元格起粘贴多行多列'),
        ('Ctrl+A', '全选当前输入框中的文字'),
    )),
    ('联机与帮助', (
        ('F8', '按住查看联机信息，松开或按 Esc 收起'),
        ('Enter', '在联机聊天框中发送消息'),
        ('F1', '打开使用教程'),
    )),
)


class LocalizedForm(QFormLayout):
    def __init__(self,parent):
        super().__init__(parent)
        self.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.setVerticalSpacing(12)

    def addRow(self,*args):
        if len(args) == 2 and isinstance(args[0],str):
            label = QLabel()
            bind(label,'text',args[0])
            return super().addRow(label,args[1])
        return super().addRow(*args)


class SettingsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window_ref = window
        self.config = window.config
        window.remember_layout()
        self.original = deepcopy(self.config.values)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(140)
        self.preview_timer.timeout.connect(self.preview)
        self.displayed = self.visual_state()
        self.width_controls = []
        self.controls = {}
        bind(self,'windowTitle','设置 — Order Flow')
        self.resize(760,680)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.forms = {}
        self.tabs._i18n_tabs = []
        self.color_buttons = {}
        for name in ['外观','布局','编辑','保存','快捷键','关于']:
            body = QWidget()
            body.setObjectName("settingsPage")
            body.setAttribute(Qt.WA_StyledBackground,True)
            form = LocalizedForm(body)
            self.forms[name] = form
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(body)
            self.tabs.addTab(scroll,tr(name))
            self.tabs._i18n_tabs.append(name)
        languages = QComboBox()
        languages._i18n_choices = [('简体中文','zh_CN'),('English','en')]
        for title,code in languages._i18n_choices:
            languages.addItem(title,code)
        languages.setCurrentIndex(languages.findData(self.config.get('language')))
        self.register('外观','language','语言',languages)
        languages.currentIndexChanged.connect(lambda index:self.live('language',languages.itemData(index)))
        self.combo('外观','theme','主题',list(PRESETS)+['自定义'])
        for key,label in LABELS.items():
            button = QPushButton()
            bind(button,'accessibleName',label)
            self.color_buttons[key] = button
            button.clicked.connect(lambda checked=False,k=key:self.choose_color(k))
            self.forms['外观'].addRow(label,button)
        for key,label in [('ui_font','界面字体'),('title_font','标题字体'),('body_font','正文字体')]:
            widget = QFontComboBox()
            widget.setCurrentFont(QFont(self.config.get(key)))
            self.register('外观',key,label,widget)
            widget.currentFontChanged.connect(lambda font,k=key:self.live(k,font.family()))
        for key,label,low,high in [('ui_size','界面字号',8,32),('title_size','标题字号',8,36),('body_size','正文字号',8,40),('spacing','卡片间距',0,24),('header_height','标题栏高度',28,72)]:
            self.spin('外观',key,label,low,high)
        self.check('布局','show_orders','显示条例栏')
        self.check('布局','show_notes','显示便签栏')
        for index,title in enumerate(['条例栏宽度','文本栏宽度','便签栏宽度']):
            spin = QSpinBox()
            spin.setRange(100,3000)
            spin.setValue(self.config.get('sizes')[index])
            self.width_controls.append(spin)
            spin.valueChanged.connect(lambda value,i=index:self.width_change(i,value))
            self.forms['布局'].addRow(title,spin)
        self.forms['布局'].addRow(QLabel('也可以直接拖动主窗口分隔线调整栏宽。'))
        for key,label in [('order_name','新建条例名称'),('text_name','新建文本名称'),('note_name','新建便签名称')]:
            value = self.config.get(key)
            edit = QLineEdit(tr(value) if value == DEFAULTS[key] else value)
            self.register('编辑',key,label,edit)
            edit.textChanged.connect(lambda value,k=key:self.live(k,value or DEFAULTS[k]))
        for key,label in [('expanded','默认展开'),('confirm_empty','空卡片删除确认'),('confirm_delete','普通删除确认')]:
            self.check('编辑',key,label)
        self.forms['编辑'].addRow(QLabel('正文自动换行，仅支持纵向滚动。'))
        self.forms['编辑'].addRow(QLabel('含子条例或关联文本的条例始终确认删除。'))
        shortcut = QCheckBox()
        shortcut.setChecked(self.config.get('desktop_shortcut'))
        self.controls['desktop_shortcut'] = ('保存',shortcut)
        shortcut.toggled.connect(lambda value:self.live('desktop_shortcut',value))
        shortcut_field = QWidget()
        shortcut_layout = QVBoxLayout(shortcut_field)
        shortcut_layout.setContentsMargins(0,0,0,0)
        shortcut_layout.setSpacing(5)
        shortcut_layout.addWidget(shortcut)
        shortcut_hint = QLabel('关闭后不再自动创建；已有快捷方式可手动删除。')
        shortcut_hint.setObjectName('desktopShortcutHint')
        shortcut_hint.setWordWrap(True)
        shortcut_hint.setStyleSheet('font-size:10pt;')
        shortcut_layout.addWidget(shortcut_hint)
        self.forms['保存'].addRow('自动创建桌面快捷方式（Windows）',shortcut_field)
        self.forms['保存'].labelForField(shortcut_field).setAlignment(Qt.AlignLeft|Qt.AlignTop)
        self.check('保存','close_to_tray','关闭窗口时最小化到系统托盘')
        tray_hint=QLabel()
        bind(tray_hint,'text','联机会话会继续运行。点击托盘图标恢复窗口，右键可退出软件。')
        tray_hint.setWordWrap(True)
        tray_hint.setStyleSheet('font-size:10pt;')
        self.forms['保存'].addRow(tray_hint)
        for key,label in [('reopen_tabs','启动时重新打开上次标签页'),('autosave','自动保存（仅有路径的文档）'),('backup','覆盖前备份'),('recovery','异常恢复（独立于自动保存）')]:
            self.check('保存',key,label)
        autosave_hint=QLabel();bind(autosave_hint,'text','联机项目暂停自动保存，私人标签页仍按原设置保存；异常恢复继续工作。')
        autosave_hint.setWordWrap(True);self.forms['保存'].addRow(autosave_hint)
        for key,label,low,high in [('autosave_minutes','自动保存间隔（分钟）',1,120),('backup_count','备份保留数量',1,100),('recovery_seconds','恢复间隔（秒）',10,600)]:
            self.spin('保存',key,label,low,high)
        edit = QLineEdit(self.config.get('backup_dir'))
        bind(edit,'placeholderText','留空使用软件本地数据目录')
        self.register('保存','backup_dir','备份位置',edit)
        edit.textChanged.connect(lambda value:self.live('backup_dir',value))
        choose = QPushButton('选择备份目录…')
        def pick_backup():
            from pathlib import Path
            folder=Path(edit.text())
            if not folder.is_absolute() or not folder.is_dir():
                folder=dialog_directory()
            selected=QFileDialog.getExistingDirectory(self,tr('备份目录'),str(folder),options=QFileDialog.DontUseNativeDialog)
            if selected:edit.setText(selected)
        choose.clicked.connect(lambda:window.safe(pick_backup))
        self.forms['保存'].addRow(choose)
        shortcuts=self.forms['快捷键']
        shortcuts.setVerticalSpacing(6)
        shortcuts.setHorizontalSpacing(16)
        for title,rows in SHORTCUT_GROUPS:
            heading=bind(QLabel(),'text',title)
            heading.setObjectName('shortcutHeading')
            shortcuts.addRow(heading)
            if title=='条例与卡片':
                hint=bind(QLabel(),'text','选中标题后，打开「设置 → 卡片操作」或右键菜单。「复制为」可选 Markdown、TOML、纯文本、仅名称。条例另有仅条例结构和项目模板。')
                hint.setWordWrap(True)
                shortcuts.addRow(hint)
            for keys,description in rows:
                key=QLabel(keys)
                key.setObjectName('shortcutKey')
                key.setAlignment(Qt.AlignCenter)
                detail=bind(QLabel(),'text',description)
                detail.setWordWrap(True)
                shortcuts.addRow(key,detail)
        about = QLabel('Order Flow 3.0.0rc7\n文件容器版本：2\n默认离线，支持局域网联机\n\n依赖许可：\nPython — PSF\nPySide6 / Qt — LGPL v3（动态链接）\ntomlkit — MIT\ncryptography — Apache 2.0 / BSD\nPyInstaller — GPL v2 + 运行时例外\n详见项目 THIRD_PARTY_NOTICES.md 与 LICENSES。')
        about.setWordWrap(True)
        self.forms['关于'].addRow(about)
        url='https://github.com/DBCS5201314/order-flow'
        repo=QLabel(f'<a href="{url}">{url}</a>')
        repo.setObjectName('projectRepository')
        repo.setOpenExternalLinks(True)
        repo.setTextInteractionFlags(Qt.TextBrowserInteraction)
        repo.setWordWrap(True)
        self.forms['关于'].addRow('GitHub',repo)
        row = QHBoxLayout()
        reset = QPushButton('恢复本分类默认')
        reset.clicked.connect(self.reset_category)
        self.editable_tabs={category for category,_ in self.controls.values()}
        self.tabs.currentChanged.connect(lambda i: reset.setEnabled(self.tabs._i18n_tabs[i] in self.editable_tabs))
        reset_all = QPushButton('恢复全部默认')
        reset_all.clicked.connect(self.reset_all)
        row.addWidget(reset)
        row.addWidget(reset_all)
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel|QDialogButtonBox.Apply)
        self.apply_button=buttons.button(QDialogButtonBox.Apply)
        self.apply_button.clicked.connect(self.apply_changes)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for widget in self.findChildren(QLabel)+self.findChildren(QPushButton):
            if widget.text() in EN and not hasattr(widget,'_i18n_bindings'):
                bind(widget,'text',widget.text())
        self.sync_color_swatches()
        self.sync_default_names()
        retranslate(self)

        # A wheel gesture belongs to the page, even when a field has focus.
        # Leave the separate popup list alone so it can still scroll normally.
        for field in self.tabs.findChildren(QComboBox)+self.tabs.findChildren(QSpinBox):
            field.setFocusPolicy(Qt.StrongFocus)
            field.installEventFilter(self)
            if field.lineEdit() is not None:
                field.lineEdit().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type()==QEvent.Wheel and isinstance(obj,(QComboBox,QSpinBox,QLineEdit)):
            page = self.tabs.currentWidget()
            if not page or not page.isAncestorOf(obj):
                return super().eventFilter(obj,event)
            QCoreApplication.sendEvent(page.viewport(),event.clone())
            event.accept()
            return True
        return super().eventFilter(obj,event)

    def sync_default_names(self):
        for key in ("order_name","text_name","note_name"):
            widget = self.controls[key][1]
            if self.config.get(key) == DEFAULTS[key]:
                blocked = widget.blockSignals(True)
                widget.setText(tr(DEFAULTS[key]))
                widget.blockSignals(blocked)

    def sync_color_swatches(self):
        colors=palette(self.config)
        for key,button in self.color_buttons.items():
            color = colors[key]
            if button.text()==color.upper() and not button.icon().isNull():continue
            pixmap = QPixmap(20,20)
            pixmap.fill(QColor(color))
            button.setIcon(QIcon(pixmap))
            button.setText(color.upper())
            button.setToolTip(color.upper())

    def register(self,tab,key,label,widget):
        self.controls[key] = (tab,widget)
        self.forms[tab].addRow(label,widget)

    CARD_KEYS = {'title_size','title_font','body_size','body_font','spacing','header_height'}
    UI_KEYS = {'ui_font','ui_size'}
    LAYOUT_KEYS = {'show_orders','show_notes','sizes'}

    def visual_state(self):
        keys=self.CARD_KEYS | self.UI_KEYS | self.LAYOUT_KEYS | {'language'}
        return {**{k:deepcopy(self.config.get(k)) for k in keys},'colors':palette(self.config)}

    def preview(self):
        self.preview_timer.stop()
        w=self.window_ref
        state=self.visual_state()
        changed={k for k in state if state[k]!=self.displayed[k]}
        if not changed:return
        colors={k for k,v in state['colors'].items() if self.displayed['colors'].get(k)!=v}
        panel_keys={key for key in colors if key.endswith(('_background','_accent'))}
        global_style=bool(changed & self.UI_KEYS or colors-panel_keys)
        language='language' in changed
        if language:
            w.switch_language(state['language'],persist=False,rebuild=not global_style)
            self.sync_default_names()
        if global_style:
            w.apply_theme()
        else:
            for group,key in [('orders','orders'),('text_blocks','texts'),('notes','notes')]:
                if {key+'_background',key+'_accent'} & colors:
                    pane=w.panes[group]
                    pane.apply_theme()
                    if group!='orders':
                        for view in [pane.scroll]+[page[group][0] for page in w._parked_views.values()]:
                            if view.widget():
                                view.widget().setStyleSheet('QWidget#listContent {background:'+panel_colors(self.config,group)[0]+';}')
            if not language and changed & self.CARD_KEYS:
                if (changed & self.CARD_KEYS) <= {'body_size','body_font'}:
                    for group in ('text_blocks','notes'):
                        pages=[w.panes[group].cards]+[page[group][1] for page in w._parked_views.values()]
                        for cards in pages:
                            for card in cards.values():
                                card.refresh_body_font(self.config,state['colors'])
                else:
                    for session in list(w._parked_views):w.discard_view(session)
                    w.render()
        if changed & self.LAYOUT_KEYS:w.apply_layout()
        if colors:self.sync_color_swatches()
        self.displayed=state

    def live(self,key,value):
        if self.config.get(key)==value:return
        if key == 'theme' and value == '自定义' and not self.config.get('custom'):
            self.config.values['custom'] = dict(palette(self.config))
        self.config.values[key] = value
        if key in self.CARD_KEYS | self.UI_KEYS:
            self.preview_timer.start()
        elif key in {'language','theme','show_orders','show_notes'}:
            self.preview()

    def width_change(self,index,value):
        self.config.values['sizes'][index] = value
        self.preview_timer.start()

    def combo(self,tab,key,label,items):
        widget = QComboBox()
        widget._i18n_choices = [(item,item) for item in items]
        for item in items:
            widget.addItem(tr(item),item)
        widget.setCurrentIndex(widget.findData(self.config.get(key)))
        self.register(tab,key,label,widget)
        widget.currentIndexChanged.connect(lambda index:self.live(key,widget.itemData(index)))

    def spin(self,tab,key,label,low,high):
        widget = QSpinBox()
        widget.setRange(low,high)
        widget.setValue(self.config.get(key))
        self.register(tab,key,label,widget)
        widget.valueChanged.connect(lambda value:self.live(key,value))

    def check(self,tab,key,label):
        widget = QCheckBox()
        widget.setChecked(self.config.get(key))
        self.register(tab,key,label,widget)
        widget.toggled.connect(lambda value:self.live(key,value))

    def choose_color(self,key):
        value = QColorDialog.getColor(QColor(palette(self.config)[key]),self,tr(LABELS[key]),options=QColorDialog.DontUseNativeDialog)
        if value.isValid():
            if self.config.get('theme') != '自定义':
                self.config.values['custom'] = dict(palette(self.config))
            self.config.values['custom'][key] = value.name()
            self.config.values['theme'] = '自定义'
            combo=self.controls['theme'][1]
            with QSignalBlocker(combo):combo.setCurrentIndex(combo.findData('自定义'))
            self.preview()

    def reset_category(self):
        tab = self.tabs._i18n_tabs[self.tabs.currentIndex()]
        for key,(category,widget) in self.controls.items():
            if category == tab:
                self.config.values[key] = deepcopy(DEFAULTS[key])
        if tab == '外观':
            self.config.values['custom'] = {}
        if tab == '布局':
            self.config.values['sizes'] = deepcopy(DEFAULTS['sizes'])
        self.sync_controls()

    def reset_all(self):
        # Preserve history and geometry; no user document is modified.
        workspace = deepcopy(self.config.get('last_tabs'))
        active_tab = self.config.get('last_active_tab')
        geometry = self.config.values.get('geometry')
        recent = self.config.get('recent')
        tutorial_seen = self.config.get('tutorial_seen')
        self.config.values = deepcopy(DEFAULTS)
        if geometry is not None:
            self.config.values['geometry'] = geometry
        self.config.values['recent'] = recent
        self.config.values['tutorial_seen'] = tutorial_seen
        self.config.values['last_tabs'] = workspace
        self.config.values['last_active_tab'] = active_tab
        self.sync_controls()

    def sync_controls(self):
        for key,(_,widget) in self.controls.items():
            value = self.config.get(key)
            widget.blockSignals(True)
            if isinstance(widget,QCheckBox): widget.setChecked(value)
            elif isinstance(widget,QSpinBox): widget.setValue(value)
            elif isinstance(widget,QFontComboBox): widget.setCurrentFont(QFont(value))
            elif isinstance(widget,QComboBox): widget.setCurrentIndex(widget.findData(value))
            else: widget.setText(value)
            widget.blockSignals(False)
        for index,widget in enumerate(self.width_controls):
            widget.blockSignals(True)
            widget.setValue(self.config.get('sizes')[index])
            widget.blockSignals(False)
        self.preview()
        self.sync_default_names()
        self.sync_color_swatches()

    def apply_changes(self):
        self.preview()
        if self.config.values==self.original and self.config.path.exists():return True
        shortcut_changed=self.config.get('desktop_shortcut')!=self.original['desktop_shortcut']
        try:
            self.config.save()
        except OSError as exc:
            self.window_ref.error(tr('无法保存偏好设置：{v0}',v0=exc))
            return False
        self.original=deepcopy(self.config.values)
        if shortcut_changed:self.window_ref.update_desktop_shortcut()
        return True

    def accept(self):
        if self.apply_changes():super().accept()

    def reject(self):
        self.config.values = deepcopy(self.original)
        self.preview()
        super().reject()
