from copy import deepcopy
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QColor, QFont, QPixmap, QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTabWidget,QWidget,QFormLayout,
    QComboBox,QSpinBox,QCheckBox,QLineEdit,QPushButton,QDialogButtonBox,QColorDialog,QFontComboBox,
    QLabel,QScrollArea,QFileDialog)
from app.services.config import DEFAULTS
from app.themes.palette import PRESETS, BLUE, LABELS, palette
from app.services.i18n import tr, bind, retranslate, set_language, EN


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
        choose.clicked.connect(lambda:edit.setText(QFileDialog.getExistingDirectory(self,tr('备份目录'),options=QFileDialog.DontUseNativeDialog) or edit.text()))
        self.forms['保存'].addRow(choose)
        for text in ['F1　打开使用教程','按住 F8　查看联机信息，松手收起','Ctrl+N / Ctrl+O　新建 / 打开','Ctrl+S / Ctrl+Shift+S　保存 / 另存为','Ctrl+W　关闭文档','Ctrl+Shift+E　导出 Markdown',
                     'Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z　撤销 / 重做','F2　重命名选中卡片','Delete　删除卡片（正文内只删除文字）',
                     'Esc　取消重命名或拖动','Ctrl+C / X / V / A　复制 / 剪切 / 粘贴 / 全选']:
            self.forms['快捷键'].addRow(QLabel(text))
        about = QLabel('Order Flow 2.2.3\n文件格式版本：1\n默认离线，支持局域网联机\n\n依赖许可：\nPython — PSF\nPySide6 / Qt — LGPL v3（动态链接）\ntomlkit — MIT\ncryptography — Apache 2.0 / BSD\nPyInstaller — GPL v2 + 运行时例外\n详见项目 THIRD_PARTY_NOTICES.md 与 LICENSES。')
        about.setWordWrap(True)
        self.forms['关于'].addRow(about)
        row = QHBoxLayout()
        reset = QPushButton('恢复本分类默认')
        reset.clicked.connect(self.reset_category)
        reset_all = QPushButton('恢复全部默认')
        reset_all.clicked.connect(self.reset_all)
        row.addWidget(reset)
        row.addWidget(reset_all)
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for widget in self.findChildren(QLabel)+self.findChildren(QPushButton):
            if widget.text() in EN and not hasattr(widget,'_i18n_bindings'):
                bind(widget,'text',widget.text())
        self.sync_color_swatches()
        self.sync_default_names()
        retranslate(self)

    def sync_default_names(self):
        for key in ("order_name","text_name","note_name"):
            widget = self.controls[key][1]
            if self.config.get(key) == DEFAULTS[key]:
                blocked = widget.blockSignals(True)
                widget.setText(tr(DEFAULTS[key]))
                widget.blockSignals(blocked)

    def sync_color_swatches(self):
        for key,button in self.color_buttons.items():
            color = palette(self.config)[key]
            pixmap = QPixmap(20,20)
            pixmap.fill(QColor(color))
            button.setIcon(QIcon(pixmap))
            button.setText(color.upper())
            button.setToolTip(color.upper())

    def register(self,tab,key,label,widget):
        self.controls[key] = (tab,widget)
        self.forms[tab].addRow(label,widget)

    def live(self,key,value):
        if key == 'theme' and value == '自定义' and not self.config.get('custom'):
            self.config.values['custom'] = dict(palette(self.config))
        self.config.values[key] = value
        if key == 'language':
            self.window_ref.switch_language(value,persist=False)
            self.sync_default_names()
        else:
            self.window_ref.apply_theme()
        self.sync_color_swatches()
        retranslate(self)

    def width_change(self,index,value):
        self.config.values['sizes'][index] = value
        self.window_ref.apply_layout()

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
            self.controls['theme'][1].setCurrentIndex(self.controls['theme'][1].findData('自定义'))
            self.window_ref.apply_theme()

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
        self.window_ref.switch_language(self.config.get('language'),persist=False)
        self.sync_default_names()
        self.window_ref.apply_theme()
        self.window_ref.apply_layout()
        self.sync_color_swatches()
        retranslate(self)

    def accept(self):
        self.config.save()
        self.window_ref.apply_theme()
        self.window_ref.update_desktop_shortcut()
        super().accept()

    def reject(self):
        self.config.values = self.original
        self.window_ref.switch_language(self.config.get('language'),persist=False)
        self.window_ref.apply_theme()
        self.window_ref.apply_layout()
        super().reject()
