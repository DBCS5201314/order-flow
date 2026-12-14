"""Timed status messages float above the content without consuming layout space."""
from PySide6.QtCore import Qt,QEvent
from PySide6.QtWidgets import QStatusBar,QLabel


class NoticeStatusBar(QStatusBar):
    def __init__(self,window,host):
        super().__init__(window)
        self.host = host
        self.setSizeGripEnabled(False)
        # Retain the normal showMessage/currentMessage/timeout API without a row.
        self.setFixedHeight(0)
        self.notice = QLabel(host)
        self.notice.setObjectName('transientNotice')
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        self.notice.hide()
        host.installEventFilter(self)
        self.messageChanged.connect(self.refresh)

    def refresh(self,*args):
        message = self.currentMessage()
        if not message:
            self.notice.hide()
            return
        self.notice.ensurePolished()
        available = max(1,self.host.width()-40)
        metrics = self.notice.fontMetrics()
        natural_width = metrics.horizontalAdvance(message)
        width = min(available,natural_width+30)
        height = metrics.height()+18
        self.notice.setAccessibleName(message)
        text_width = max(1,width-26)
        self.notice.setText(message if natural_width<=text_width else metrics.elidedText(message,Qt.ElideMiddle,text_width))
        self.notice.setGeometry((self.host.width()-width)//2,max(0,self.host.height()-height-18),width,height)
        self.notice.show()
        self.notice.raise_()

    def eventFilter(self,watched,event):
        if watched is self.host and event.type() in (QEvent.Resize,QEvent.StyleChange,QEvent.FontChange):
            self.refresh()
        return super().eventFilter(watched,event)
