"""Press-and-hold LAN status peek. Does not create connections or steal focus."""
from shiboken6 import isValid
from PySide6.QtCore import QObject,QEvent,Qt,QPoint
from PySide6.QtWidgets import QApplication,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QWidget
from app.services.i18n import tr
from app.themes.palette import palette


def peek_position(center_x,below_y,size,available):
    """Center beneath the title where possible; keep six pixels inside a screen.

    QRect.right/bottom are inclusive. Subtracting the full width/height there
    would add an unwanted extra pixel and shift even a normally centered peek.
    Screen origins may be negative on a secondary monitor.
    """
    bounds=available.adjusted(6,6,-6,-6)
    left=center_x-(size.width()-1)//2
    x=max(bounds.left(),min(left,bounds.right()-size.width()+1))
    y=max(bounds.top(),min(below_y,bounds.bottom()-size.height()+1))
    return QPoint(x,y)


class NetworkPeek(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.w=window;self.pressed=False
        self.frame=QFrame(window,Qt.ToolTip|Qt.FramelessWindowHint)
        self.frame.setObjectName('networkPeek')
        self.frame.setAttribute(Qt.WA_ShowWithoutActivating)
        self.frame.setAttribute(Qt.WA_TransparentForMouseEvents)
        box=QVBoxLayout(self.frame);box.setContentsMargins(16,12,16,12);box.setSpacing(8)
        self.labels=[]
        for _ in range(6):
            label=QLabel();label.setTextFormat(Qt.PlainText);label.setWordWrap(True)
            box.addWidget(label);self.labels.append(label)
        self.member_rows=[]
        for _ in range(12):
            row=QWidget();line=QHBoxLayout(row);line.setContentsMargins(0,0,0,0);line.setSpacing(6)
            dot=QLabel('●');text=QLabel();text.setTextFormat(Qt.PlainText)
            line.addWidget(dot);line.addWidget(text,1);box.addWidget(row);row.hide()
            self.member_rows.append((row,dot,text))
        self.frame.setFixedWidth(380)
        QApplication.instance().installEventFilter(self)
        window.network.changed.connect(self.update)
        self.frame.hide()

    def update(self):
        if not self.frame.isVisible():return
        net=self.w.network;p=palette(self.w.config)
        self.frame.setStyleSheet(f"QFrame#networkPeek {{background:{p['window']};border:1px solid {p['border']};border-radius:5px;}}")
        connection,sync,saved=net.status_lines()
        session=net.session
        name=session.store.path.name if session and session.store.path else session.document_label or tr('未命名.ofd') if session else ''
        mode=tr('协作编辑') if net.mode=='edit' else tr('只读分享')
        roles={'host':tr('房主'),'admin':tr('管理员'),'editor':tr('编辑成员'),'viewer':tr('只读成员')}
        rows=[]
        for ident,member in net.members.items():
            pos=net.presences.get(ident) or next((dict(group=g,card=i) for (g,i),owner in net.locks.items() if owner==ident),None)
            item=session.controller.item(pos['group'],pos['card']) if session and pos else None
            location=item['name'] if item else tr('空闲')
            rows.append((member['color'],f"{member['name']} · {roles[net.effective_role(ident)]} · {location}"))
        values=[connection,name+(' · '+mode if session else ''),sync,saved,
                tr('联机项目：本机自动保存已暂停') if session else '',
                tr('未读修改：{v0} · 未读聊天：{v1}',v0=len(net.unread),v1=net.chat_unread) if session else '']
        for label,value in zip(self.labels,values):label.setText(value);label.setVisible(bool(value))
        for index,(row,dot,text) in enumerate(self.member_rows):
            row.setVisible(index<len(rows))
            if index<len(rows):
                color,value=rows[index];dot.setStyleSheet('color:'+color+';')
                text.setText(text.fontMetrics().elidedText(value,Qt.ElideRight,315))
        screen=self.w.screen().availableGeometry()
        self.frame.setMaximumHeight(max(100,screen.height()-20));self.frame.adjustSize()
        anchor=self.w.brand if self.w.brand.isVisible() else self.w.top
        center=anchor.mapToGlobal(anchor.rect().center())
        point=self.w.top.mapToGlobal(self.w.top.rect().bottomLeft()+QPoint(0,8))
        self.frame.move(peek_position(center.x(),point.y(),self.frame.size(),screen))

    def reveal(self):
        if not self.pressed or not self.w.isActiveWindow():return
        self.frame.show();self.update()

    def cancel(self):
        self.pressed=False;self.frame.hide()

    def eventFilter(self,obj,event):
        if not isValid(self.w) or not isValid(self.frame):return False
        kind=event.type()
        if kind in (QEvent.ShortcutOverride,QEvent.KeyPress) and event.key()==Qt.Key_F8:
            belongs=obj is self.w or (isinstance(obj,QWidget) and self.w.isAncestorOf(obj))
            if belongs and self.w.isActiveWindow() and self.w.isVisible() and event.modifiers()==Qt.NoModifier:
                if kind==QEvent.ShortcutOverride:
                    event.accept();return True
                # Qt may emit repeated press/release pairs while a key is held.
                # They must neither reopen an Esc-dismissed peek nor flicker it.
                if not event.isAutoRepeat():
                    self.pressed=True;self.reveal()
                return True
        if kind==QEvent.KeyRelease and event.key()==Qt.Key_F8 and self.pressed:
            if not event.isAutoRepeat():self.cancel()
            return True
        if kind==QEvent.KeyPress and event.key()==Qt.Key_Escape and self.pressed:
            self.cancel();return True
        if kind==QEvent.ApplicationDeactivate or (obj is self.w and kind in (QEvent.Hide,QEvent.Close,QEvent.WindowDeactivate)):
            self.cancel()
        elif self.frame.isVisible() and obj in (self.w,self.w.top,self.w.brand) and kind in (QEvent.Move,QEvent.Resize):
            self.update()
        return super().eventFilter(obj,event)
