"""Native create/join/member-management UI. No networking until user submits."""
import ipaddress
from PySide6.QtCore import Qt,QEvent as QtCoreEvent,QSignalBlocker
from PySide6.QtGui import QColor,QPixmap,QPainter,QIcon
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QTabWidget,QWidget,
    QFormLayout,QComboBox,QLineEdit,QCheckBox,QSpinBox,QPushButton,QRadioButton,QButtonGroup,
    QTreeWidget,QTreeWidgetItem,QApplication,QScrollArea,QPlainTextEdit)
from app.services.i18n import tr,bind,retranslate
from app.views.settings import LocalizedForm
from app.themes.palette import palette,panel_colors,contrast,mix


def label(text):
    value=QLabel();value.setTextFormat(Qt.PlainText);bind(value,'text',text);value.setWordWrap(True);return value


class NetworkDialog(QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.w=window;self.net=window.network;self.signature=None
        bind(self,'windowTitle','联机');self.resize(760,680);self.setMinimumSize(600,480)
        self.setObjectName('networkDialog');self.role_signature=None
        layout=QVBoxLayout(self);layout.setContentsMargins(9,9,9,9);layout.setSpacing(10)
        header=QHBoxLayout();title=label('局域网联机');title.setStyleSheet('font-size:14pt;font-weight:600;')
        header.addWidget(title);header.addStretch();self.status=label('未连接');header.addWidget(self.status);layout.addLayout(header)
        self.error=label('');self.error.setWordWrap(True);self.error.hide();layout.addWidget(self.error)
        self.tabs=QTabWidget();self.tabs._i18n_tabs=['创建房间','加入房间','房间成员','房间聊天','联机指南']
        layout.addWidget(self.tabs)
        create=QWidget();form=LocalizedForm(create)
        self.projects=QComboBox()
        for session in window.sessions:
            if session.network_role is None and session.controller.active:
                self.projects.addItem(session.store.path.name if session.store.path else session.document_label or tr('未命名.ofd'),session)
                if session is window.session:self.projects.setCurrentIndex(self.projects.count()-1)
        form.addRow(tr('共享项目'),self.projects)
        form.addRow(label('仅共享此项目，其他标签页保持私有。'))
        self.edit=QRadioButton();bind(self.edit,'text','协作编辑');self.view=QRadioButton();bind(self.view,'text','只读分享')
        self.view.setChecked(True);self.modes=QButtonGroup(self);self.modes.addButton(self.edit);self.modes.addButton(self.view)
        modes=QHBoxLayout();modes.addWidget(self.edit);modes.addWidget(self.view);form.addRow(tr('房间模式'),modes)
        self.name=QLineEdit();self.name.setMaxLength(24);self.name.setText(tr('房主'));form.addRow(tr('我的昵称'),self.name)
        self.password=QLineEdit();self.password.setMaxLength(128);self.password.setEchoMode(QLineEdit.Password)
        bind(self.password,'placeholderText','设置 6–128 位房间密码');form.addRow(tr('房间密码'),self.password)
        self.download=QCheckBox();bind(self.download,'text','允许成员下载或导出副本');form.addRow(self.download)
        self.port=QSpinBox();self.port.setRange(1024,65535);self.port.setValue(37631)
        advanced=QPushButton();bind(advanced,'text','高级设置');advanced.setCheckable(True)
        self.port_field=QWidget();port_layout=LocalizedForm(self.port_field);port_layout.addRow('端口',self.port)
        self.port_field.hide();advanced.toggled.connect(self.port_field.setVisible)
        form.addRow(advanced);form.addRow(self.port_field)
        form.addRow(label('按卡片取得编辑权；房主可授予管理员结构和颜色权限。'))
        form.addRow(label('首次使用请允许专用网络访问本应用，不需要关闭防火墙。'))
        self.create_button=QPushButton();bind(self.create_button,'text','创建房间');self.create_button.clicked.connect(lambda:self.run(self.create))

        form.addRow(self.create_button);self.add_page(create,'创建房间')
        join=QWidget();form=LocalizedForm(join)
        self.invite=QLineEdit(self.net.last_invite);bind(self.invite,'placeholderText','粘贴房主提供的 wss:// 邀请链接')
        form.addRow(tr('邀请链接'),self.invite)
        form.addRow(label('链接包含房间证书指纹，请通过可信方式向房主核对。'))
        self.join_name=QLineEdit(self.net.last_name or tr('成员'));self.join_name.setMaxLength(24);form.addRow(tr('我的昵称'),self.join_name)
        self.join_password=QLineEdit();self.join_password.setMaxLength(128);self.join_password.setEchoMode(QLineEdit.Password)
        form.addRow(tr('房间密码'),self.join_password)
        self.join_button=QPushButton();bind(self.join_button,'text','加入房间');self.join_button.clicked.connect(lambda:self.run(self.join))
        form.addRow(self.join_button);form.addRow(label('仅支持同一局域网或本机。不会注册账号或连接公网服务器。'))
        self.add_page(join,'加入房间')
        manage=QWidget();box=QVBoxLayout(manage);box.setSpacing(10)
        addresses=QHBoxLayout();self.addresses=QComboBox();addresses.addWidget(self.addresses)
        copy=QPushButton();bind(copy,'text','复制邀请链接');copy.clicked.connect(self.copy_invite);addresses.addWidget(copy);box.addLayout(addresses)
        self.link=QLineEdit();self.link.setReadOnly(True);box.addWidget(self.link)
        self.members=QTreeWidget();self.members.setColumnCount(3);self.members.setHeaderLabels([tr('成员'),tr('当前权限'),tr('位置')]);self.members.setRootIsDecorated(False)
        self.members.itemDoubleClicked.connect(lambda item,col:self.net.jump(item.data(0,Qt.UserRole)))
        self.members.setMinimumHeight(150);box.addWidget(self.members,1)
        permissions=QHBoxLayout()
        self.member_name=label('先选择成员');self.member_name.setMaximumWidth(180)
        self.role_choice=QComboBox();self.role_choice._i18n_choices=[('只读成员','viewer'),('编辑成员','editor'),('管理员','admin')]
        for text,role in self.role_choice._i18n_choices:self.role_choice.addItem(tr(text),role)
        bind(self.role_choice,'accessibleName','成员授权')
        bind(self.role_choice,'toolTip','设置个人授权；房间只读时，编辑授权暂不生效。')
        self.role_apply=QPushButton();bind(self.role_apply,'text','应用权限')
        self.role_apply.clicked.connect(lambda:self.run(lambda:self.set_role(self.role_choice.currentData())))
        self.kick_button=QPushButton();bind(self.kick_button,'text','移出成员');self.kick_button.clicked.connect(self.kick)
        permissions.addWidget(self.member_name,1);permissions.addWidget(self.role_choice)
        permissions.addWidget(self.role_apply);permissions.addWidget(self.kick_button);box.addLayout(permissions)
        self.permission_hint=label('');box.addWidget(self.permission_hint)

        self.sync=label('');box.addWidget(self.sync)
        self.saved_status=label('');box.addWidget(self.saved_status)
        self.autosave_hint=label('联机项目：本机自动保存已暂停');box.addWidget(self.autosave_hint)
        navigation=QHBoxLayout();self.unread_button=QPushButton();self.unread_button.clicked.connect(self.net.next_unread);navigation.addWidget(self.unread_button)
        jump_button=QPushButton();bind(jump_button,'text','跳转到成员');jump_button.clicked.connect(self.jump);navigation.addWidget(jump_button);box.addLayout(navigation)
        settings_toggle=QPushButton();bind(settings_toggle,'text','房间设置');settings_toggle.setCheckable(True);box.addWidget(settings_toggle)
        settings_body=QWidget();settings_layout=QVBoxLayout(settings_body);settings_layout.setContentsMargins(0,0,0,0)
        settings_body.hide();settings_toggle.toggled.connect(settings_body.setVisible);box.addWidget(settings_body)
        self.manage_mode=QComboBox();self.manage_mode.addItem(tr('只读分享'),'view');self.manage_mode.addItem(tr('协作编辑'),'edit')
        self.manage_mode.currentIndexChanged.connect(lambda _:self.change_mode());settings_layout.addWidget(self.manage_mode)
        self.manage_download=QCheckBox();bind(self.manage_download,'text','允许成员下载或导出副本')
        self.manage_download.toggled.connect(lambda value:self.net.host.permissions(allow_export=value) if self.net.host else None);settings_layout.addWidget(self.manage_download)
        show=QCheckBox();show.setChecked(self.net.show_positions);bind(show,'text','显示成员光标和鼠标');show.toggled.connect(self.show_positions);settings_layout.addWidget(show)
        bottom=QHBoxLayout();self.copy_button=QPushButton();bind(self.copy_button,'text','保存联机副本');self.copy_button.clicked.connect(lambda:self.run(self.save_copy));bottom.addWidget(self.copy_button)
        self.reconnect_button=QPushButton();bind(self.reconnect_button,'text','重新加入');self.reconnect_button.clicked.connect(self.reconnect);bottom.addWidget(self.reconnect_button)
        self.stop_button=QPushButton();bind(self.stop_button,'text','退出房间');self.stop_button.clicked.connect(lambda:self.run(self.stop));bottom.addWidget(self.stop_button);box.addLayout(bottom)
        self.add_page(manage,'房间成员')
        chat=QWidget();chat_box=QVBoxLayout(chat)
        chat_box.addWidget(label('聊天仅限本次房间会话，最多保留最近 200 条；不会写入项目或日志。'))
        self.chat_history=QPlainTextEdit();self.chat_history.setReadOnly(True)
        self.chat_history.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.chat_history.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chat_history.setMaximumBlockCount(2000);chat_box.addWidget(self.chat_history,1)
        row=QHBoxLayout();self.chat_input=QLineEdit();self.chat_input.setMaxLength(2000)
        bind(self.chat_input,'placeholderText','输入消息，按 Enter 发送')
        self.chat_send=QPushButton();bind(self.chat_send,'text','发送')
        self.chat_send.clicked.connect(lambda:self.run(self.send_chat));self.chat_input.returnPressed.connect(lambda:self.run(self.send_chat))
        row.addWidget(self.chat_input,1);row.addWidget(self.chat_send);chat_box.addLayout(row)
        self.chat_signature=None;self.add_page(chat,'房间聊天')
        guide=QWidget();guide_box=QVBoxLayout(guide)
        for heading,body in [
            ('1. 连接前准备','所有人使用新版 Order Flow，并连接同一局域网。仅支持房主主动创建、成员通过邀请加入；无需账号，不会自动搜索房间。'),
            ('2. 房主创建房间','先打开项目，在“创建房间”选择共享项目、昵称、房间模式和 6–128 位密码。只读分享用于展示，协作编辑允许成员按卡片编辑名称和正文。房主可在成员页授予管理员，允许调整结构和颜色；管理员在只读分享时也可编辑，仍需取得卡片锁。'),
            ('3. 邀请成员','创建后到“房间成员”，选择本机局域网 IPv4 地址并复制邀请链接。127.0.0.1 仅供同一电脑测试。通过可信渠道把完整链接和密码交给成员，并核对链接中的证书指纹。'),
            ('4. 成员加入','进入“加入房间”，粘贴完整 wss:// 邀请链接，填写昵称和密码。共享项目会在独立标签页打开，其他私人标签页不会共享。'),
            ('5. 查看与交流','单击“联机”打开管理界面；按住 F8 查看标题下方的居中浮框，松手收起。房主可在成员列表下方选人、设置编辑或只读授权，点击“应用权限”随时生效；身份列显示当前有效权限。双击成员可定位卡片；“房间聊天”可发送文字。'),
            ('6. 同步与保存','“修改已同步”只表示修改已传给房主；“房主已保存到磁盘”才表示正式保存。联机项目在本机暂停自动保存，由房主使用 Ctrl+S 确认存档；私人标签页与异常恢复不受影响。成员仅在获准时可下载副本。'),
            ('7. 无法连接或断线','确认同一局域网、房主仍在共享、邀请地址与密码正确；访客 Wi-Fi 或网络隔离可能阻止连接。Windows 防火墙请选择允许专用网络，不需要关闭防火墙。端口冲突可在高级设置修改后重新创建。断线不会自动重连；有未同步修改时先保存草稿副本，再重新加入。'),
            ('8. 表格编辑','双击单元格编辑，按 Enter 同步。放大编辑期间整张表格锁定，点确定才同步。其他成员可复制或编辑另一张表。房主和管理员可新建和删除表格卡。')]:
            title=label(heading);title.setStyleSheet('font-weight:600;');guide_box.addWidget(title);guide_box.addWidget(label(body))
        guide_box.addStretch();self.add_page(guide,'联机指南')
        self.tabs.currentChanged.connect(self.tab_changed)
        footer=QHBoxLayout();footer.addWidget(label('适用于同一局域网，无需注册账号。'),1)
        close=QPushButton();bind(close,'text','关闭');close.clicked.connect(self.close);footer.addWidget(close);layout.addLayout(footer)
        self.addresses.currentIndexChanged.connect(self.update_invite)
        for widget in self.findChildren(QLabel):
            if not getattr(widget,'_i18n_bindings',None):bind(widget,'text',widget.text())
        self.manage_mode._i18n_choices=[('只读分享','view'),('协作编辑','edit')]
        self.members.itemSelectionChanged.connect(self.sync_member_controls)
        self.role_choice.currentIndexChanged.connect(self.update_apply_enabled)
        self.net.changed.connect(self.refresh);self.finished.connect(lambda _:self.net.changed.disconnect(self.refresh))
        self.refresh()
        if self.net.host or self.net.client:self.tabs.setCurrentIndex(2)

    def add_page(self,body,title):
        body.setObjectName('settingsPage');body.setAttribute(Qt.WA_StyledBackground,True)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(body)
        self.tabs.addTab(scroll,tr(title))

    @staticmethod
    def chat_time(value):
        from datetime import datetime
        try:return datetime.fromisoformat(value).astimezone().strftime('%H:%M')
        except ValueError:return ''

    def send_chat(self):
        self.net.send_chat(self.chat_input.text());self.chat_input.clear()

    def changeEvent(self,event):
        if event.type()==QtCoreEvent.WindowActivate and hasattr(self,'tabs') and self.tabs.currentIndex()==3 and self.net.chat_unread:
            self.net.chat_unread=0;self.net.changed.emit()
        super().changeEvent(event)

    def tab_changed(self,index):
        if index==3:
            self.net.chat_unread=0;self.net.changed.emit()

    def retranslate_ui(self):
        retranslate(self)
        self.members.setHeaderLabels([tr('成员'),tr('当前权限'),tr('位置')]);self.signature=None;self.role_signature=None;self.refresh()

    def run(self,action):
        try:action()
        except Exception as exc:
            self.error.setText(tr(str(exc)));self.error.show()

    def create(self):
        session=self.projects.currentData()
        if session is None:raise ValueError('请先打开或新建一个项目。')
        from app.network.security import certificate
        material=self.w.perform_io(tr('正在创建加密房间…'),certificate)
        self.net.host_room(session,self.name.text(),self.password.text(),'edit' if self.edit.isChecked() else 'view',self.download.isChecked(),self.port.value(),material)
        self.password.clear();self.tabs.setCurrentIndex(2);self.refresh()

    def join(self):
        self.net.join_room(self.invite.text(),self.join_name.text(),self.join_password.text())
        self.join_password.clear();self.tabs.setCurrentIndex(2);self.refresh()

    def refresh(self):
        net=self.net;active=bool(net.host or net.client)
        self.tabs.setTabEnabled(0,not active);self.tabs.setTabEnabled(1,not active);self.tabs.setTabEnabled(2,active);self.tabs.setTabEnabled(3,active)
        self.status.setText(net.status_lines()[0])
        error=getattr(net,'last_error','');self.error.setText(tr(error));self.error.setVisible(bool(error))
        self.manage_mode.blockSignals(True);self.manage_mode.setCurrentIndex(self.manage_mode.findData(net.mode));self.manage_mode.blockSignals(False)
        self.manage_mode.setEnabled(bool(net.host));self.manage_download.setEnabled(bool(net.host))
        self.manage_download.blockSignals(True);self.manage_download.setChecked(net.allow_export);self.manage_download.blockSignals(False)
        self.copy_button.setEnabled(bool(net.session and net.can_export(net.session)))
        self.reconnect_button.setEnabled(bool(net.client));self.reconnect_button.setVisible(bool(net.client))
        self.stop_button.setText(tr('结束共享') if net.host else tr('退出房间'))
        connection,sync,saved=net.status_lines()
        self.sync.setText(sync);self.saved_status.setText(saved)
        self.autosave_hint.setVisible(net.session is not None)
        self.unread_button.setText(tr('查看未读修改（{v0}）',v0=len(net.unread)))
        self.unread_button.setEnabled(bool(net.unread));self.unread_button.setVisible(bool(net.unread))
        self.chat_input.setEnabled(bool(net.host or (net.client and net.client.ready)))
        self.chat_send.setEnabled(self.chat_input.isEnabled())
        self.tabs.setTabText(3,tr('房间聊天')+(f' ({net.chat_unread})' if net.chat_unread else ''))
        signature=tuple(m['id'] for m in net.chat_messages)
        if signature!=self.chat_signature:
            self.chat_signature=signature
            bar=self.chat_history.verticalScrollBar();bottom=bar.value()>=bar.maximum()-3;before=bar.value()
            self.chat_history.setPlainText('\n\n'.join(f"{m['name']} · {self.chat_time(m['time'])}\n{m['text']}" for m in net.chat_messages))
            bar.setValue(bar.maximum() if bottom else before)
        p=palette(self.w.config)
        self.members.setStyleSheet(f"QTreeWidget {{background:{p['editor']};color:{p['ink']};border:1px solid {p['border']};border-radius:5px;}} QTreeWidget::item {{padding:8px 6px;}} QTreeWidget::item:selected {{background:{p['selected']};color:{contrast(p['selected'])};}} QHeaderView::section {{background:{p['top']};color:{p['heading']};padding:6px;border:0;}}")
        selected=self.selected()
        roster=[(i,m['name'],m['role'],next((x['card'] for x in net.presences.values() if x['id']==i),'')) for i,m in net.members.items()]
        names=tuple((g,x['id'],x['name']) for g in ('orders','text_blocks','notes') for x in net.session.controller.data[g]) if net.session else ()
        signature=repr((roster,net.mode,net.locks,names))
        if signature!=self.signature:
            self.signature=signature
            with QSignalBlocker(self.members):
                self.members.clear()
                roles={'host':tr('房主'),'admin':tr('管理员'),'editor':tr('编辑成员'),'viewer':tr('只读成员')}
                for ident,member in net.members.items():
                    position=net.presences.get(ident);location=''
                    if not position:position=next((dict(group=g,card=i) for (g,i),owner in net.locks.items() if owner==ident),None)
                    if position and net.session:
                        item=net.session.controller.item(position['group'],position['card']);location=item['name'] if item else ''
                    item=QTreeWidgetItem([member['name'],roles[net.effective_role(ident)],location]);item.setData(0,Qt.UserRole,ident);item.setText(0,member['name']);item.setToolTip(1,net.member_role_hint(ident))
                    icon=QPixmap(14,14);icon.fill(Qt.transparent);painter=QPainter(icon)
                    painter.setRenderHint(QPainter.Antialiasing);painter.setPen(Qt.NoPen);painter.setBrush(QColor(member['color']));painter.drawEllipse(2,2,10,10);painter.end()
                    item.setIcon(0,QIcon(icon));self.members.addTopLevelItem(item)
                    if ident==selected:self.members.setCurrentItem(item)
                self.members.resizeColumnToContents(0);self.members.resizeColumnToContents(1)
        self.sync_member_controls()
        if net.host and not self.addresses.count():
            addresses=[]
            for value in QNetworkInterface.allAddresses():
                try:
                    address=ipaddress.ip_address(value.toString())
                    if address.version==4 and not address.is_global and not address.is_loopback and not address.is_unspecified and not address.is_multicast:addresses.append(str(address))
                except ValueError:pass
            self.addresses.addItems(sorted(set(addresses))+['127.0.0.1'])
        self.addresses.setEnabled(bool(net.host));self.update_invite()

    def sync_member_controls(self):
        ident=self.selected();member=self.net.members.get(ident)
        signature=(ident,member['role'] if member else None,self.net.mode,bool(self.net.host))
        if signature==self.role_signature:return
        self.role_signature=signature
        editable=bool(self.net.host and member and member['role']!='host')
        self.role_choice.setEnabled(editable);self.role_apply.setEnabled(editable);self.kick_button.setEnabled(editable)
        if member:
            caption=tr('成员授权：{v0}',v0=member['name'])
            self.member_name.setText(self.member_name.fontMetrics().elidedText(caption,Qt.ElideRight,180))
            self.member_name.setToolTip(caption);self.member_name.setAccessibleName(caption)
            self.role_choice.setPlaceholderText(tr('房主') if member['role']=='host' else '')
            with QSignalBlocker(self.role_choice):
                self.role_choice.setCurrentIndex(self.role_choice.findData(member['role']))
            hint=self.net.member_role_hint(ident)
            if not self.net.host:hint=tr('仅房主可修改成员权限。')+' '+hint
            self.permission_hint.setText(hint)
        else:
            self.member_name.setText(tr('先选择成员'));self.member_name.setToolTip('')
            self.role_choice.setPlaceholderText(tr('先选择成员'))
            with QSignalBlocker(self.role_choice):self.role_choice.setCurrentIndex(-1)
            self.permission_hint.setText(tr('选择成员后可授予管理员、编辑或只读权限，点击“应用权限”生效。'))

        self.update_apply_enabled()

    def update_apply_enabled(self):
        member=self.net.members.get(self.selected())
        self.role_apply.setEnabled(bool(self.net.host and member and member['role']!='host'
            and self.role_choice.currentData() in ('editor','viewer','admin')
            and self.role_choice.currentData()!=member['role']))

    def update_invite(self):
        self.link.setText(self.net.host.invite(self.addresses.currentText() or '127.0.0.1') if self.net.host else self.net.last_invite)
        self.link.setCursorPosition(0)

    def copy_invite(self):QApplication.clipboard().setText(self.link.text())
    def selected(self):
        item=self.members.currentItem();return item.data(0,Qt.UserRole) if item else None
    def change_mode(self):
        if self.net.host:self.net.host.permissions(mode=self.manage_mode.currentData())
    def set_role(self,role):
        if self.net.host:self.net.host.permissions(member=self.selected(),role=role)
    def kick(self):
        if self.net.host:self.net.host.kick(self.selected())
    def jump(self):self.net.jump(self.selected())
    def show_positions(self,value):
        self.net.show_positions=value;self.net.refresh_cards()
    def save_copy(self):
        if self.net.session in self.w.sessions:
            self.w.tabs.setCurrentIndex(self.w.sessions.index(self.net.session));self.net.save_copy()
    def stop(self):
        if self.net.session and self.net.guest(self.net.session):
            self.w.tabs.setCurrentIndex(self.w.sessions.index(self.net.session))
            if not self.w.maybe_save():return
        self.net.stop();self.addresses.clear();self.tabs.setCurrentIndex(0);self.refresh()
    def reconnect(self):
        self.net.stop();self.invite.setText(self.net.last_invite);self.join_name.setText(self.net.last_name)
        self.tabs.setCurrentIndex(1);self.join_password.setFocus()
