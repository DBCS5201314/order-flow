import json
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QScrollArea,QTreeWidget,
    QTreeWidgetItem,QAbstractItemView)
from app.widgets.card import Card, Plus, MIME
from app.themes.palette import palette, panel_colors, mix, header_height
from app.services.i18n import tr, bind


def payload(event,window):
    try:
        value = json.loads(bytes(event.mimeData().data(MIME)))
        if isinstance(value,list) and len(value)==3 and value[2]==window.session.recovery_key:
            return value
        return None
    except (ValueError,TypeError):
        return None


class DropTree(QTreeWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ref = window
        self.setHeaderHidden(True)
        self.setIndentation(18)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setExpandsOnDoubleClick(False)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setAcceptDrops(True)
        self.setAutoScroll(True)
        self.setAutoScrollMargin(35)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        self.indicator = None
        self.edge_delta = 0
        self.edge_timer = QTimer(self)
        self.edge_timer.setInterval(60)
        self.edge_timer.timeout.connect(lambda:self.verticalScrollBar().setValue(self.verticalScrollBar().value()+self.edge_delta))
        self.setUniformRowHeights(True)

    def drawBranches(self,painter,rect,index):
        # Card.arrow is the sole expansion control, including Windows native styles.
        pass

    def dragEnterEvent(self,event):
        value = payload(event,self.window_ref)
        if value and value[0] == 'orders':
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self,event):
        target = self.itemAt(event.position().toPoint())
        value = payload(event,self.window_ref)
        if target and value and target.data(0,Qt.UserRole) in [x['id'] for x in self.window_ref.controller.siblings('orders',value[1])]:
            rect = self.visualItemRect(target)
            after = event.position().y() > rect.center().y()
            self.indicator = rect.bottom() if after else rect.top()
            event.acceptProposedAction()
        else:
            self.indicator = None
            event.ignore()
        # Native autoscroll is not reliable with external QDrag; explicitly scroll at edges.
        y = event.position().y()
        bar = self.verticalScrollBar()
        self.edge_delta = -1 if y < 35 else 1 if y > self.height()-35 else 0
        if self.edge_delta: self.edge_timer.start()
        else: self.edge_timer.stop()
        self.viewport().update()

    def dragLeaveEvent(self,event):
        self.edge_timer.stop()
        self.indicator = None
        self.viewport().update()
        event.accept()

    def dropEvent(self,event):
        self.edge_timer.stop()
        target = self.itemAt(event.position().toPoint())
        value = payload(event,self.window_ref)
        self.indicator = None
        if target and value:
            rect = self.visualItemRect(target)
            self.window_ref.safe(lambda:self.window_ref.controller.reorder('orders',value[1],target.data(0,Qt.UserRole),event.position().y()>rect.center().y()))
            event.acceptProposedAction()
        self.viewport().update()

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.indicator is not None:
            painter = QPainter(self.viewport())
            painter.setPen(QPen(QColor(palette(self.window_ref.config)['button']),3))
            painter.drawLine(0,self.indicator,self.width(),self.indicator)


class DropList(QWidget):
    def __init__(self, window, group, scroll):
        super().__init__()
        self.window_ref, self.group, self.scroll = window, group, scroll
        self.setAcceptDrops(True)
        self.indicator = None
        self.cards = []
        self.edge_delta = 0
        self.edge_timer = QTimer(self)
        self.edge_timer.setInterval(60)
        self.edge_timer.timeout.connect(lambda:self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().value()+self.edge_delta))

    def target(self,event):
        point = event.position().toPoint()
        return next((c for c in self.cards if c.geometry().contains(point)),None)

    def dragEnterEvent(self,event):
        value = payload(event,self.window_ref)
        if value and value[0] == self.group:
            event.acceptProposedAction()

    def dragMoveEvent(self,event):
        value, card = payload(event,self.window_ref), self.target(event)
        if value and card and card.ident in [x['id'] for x in self.window_ref.controller.siblings(self.group,value[1])]:
            self.indicator = card.y()+card.height() if event.position().y()>card.geometry().center().y() else card.y()
            event.acceptProposedAction()
        else:
            self.indicator = None
            event.ignore()
        y = self.scroll.viewport().mapFromGlobal(self.mapToGlobal(event.position().toPoint())).y()
        bar = self.scroll.verticalScrollBar()
        self.edge_delta = -18 if y < 35 else 18 if y > self.scroll.viewport().height()-35 else 0
        if self.edge_delta: self.edge_timer.start()
        else: self.edge_timer.stop()
        self.update()

    def dragLeaveEvent(self,event):
        self.edge_timer.stop()
        self.indicator = None
        self.update()

    def dropEvent(self,event):
        self.edge_timer.stop()
        value, card = payload(event,self.window_ref), self.target(event)
        self.indicator = None
        if value and card:
            self.window_ref.safe(lambda:self.window_ref.controller.reorder(self.group,value[1],card.ident,event.position().y()>card.geometry().center().y()))
            event.acceptProposedAction()
        self.update()

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.indicator is not None:
            painter = QPainter(self)
            painter.setPen(QPen(QColor(palette(self.window_ref.config)['button']),3))
            painter.drawLine(0,self.indicator,self.width(),self.indicator)


class Pane(QWidget):
    def __init__(self,window,group,title):
        super().__init__()
        self.window_ref,self.group = window,group
        self.setObjectName("pane_"+group)
        self.setAttribute(Qt.WA_StyledBackground,True)
        self.setMinimumWidth(135 if group != 'text_blocks' else 240)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8,4,8,9)
        layout.setSpacing(10)
        heading = QWidget()
        heading.setObjectName("paneHeading")
        heading.setAttribute(Qt.WA_StyledBackground,True)
        self.heading = heading
        row = QHBoxLayout(heading)
        row.setContentsMargins(8,6,4,4)
        self.title = QLabel(title)
        bind(self.title,'text',title)
        self.plus = Plus()
        self.plus.setText('＋')
        self.plus.setFixedSize(34,34)
        self.plus.setStyleSheet('font-size:28pt; border:0; background:transparent;')
        bind(self.plus,'toolTip','添加卡片')
        self.plus.clicked.connect(lambda:window.add_card(group))
        row.addWidget(self.title,1)
        row.addWidget(self.plus)
        layout.addWidget(heading)
        if group == 'orders':
            self.tree = DropTree(window)
            layout.addWidget(self.tree)
        else:
            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            layout.addWidget(self.scroll)
        self.cards = {}
        self.apply_theme()

    def apply_theme(self):
        background,accent = panel_colors(self.window_ref.config,self.group)
        border = mix(background,accent,.35)
        self.setStyleSheet(f"QWidget#{self.objectName()} {{background:{background}; border:1px solid {border}; border-radius:10px;}}")
        self.heading.setStyleSheet(f"QWidget#paneHeading {{background:{background}; border:0; border-bottom:1px solid {border};}}")
        self.title.setStyleSheet(f"color:{accent}; font-size:17pt; font-weight:600; border:0;")
        self.plus.setStyleSheet(f"QToolButton {{color:{accent}; background:{mix(background,accent,.08)}; border:1px solid {border}; font-size:22pt; padding:0; border-radius:7px;}} QToolButton:hover {{background:{mix(background,accent,.16)}; border:1px solid {accent};}}")

    def rebuild(self):
        window = self.window_ref
        config = window.config
        self.cards = {}
        if self.group == 'orders':
            self.tree.clear()
            nodes = {}
            self.nodes = nodes
            for item in window.controller.data['orders']:
                node = QTreeWidgetItem()
                node.setData(0,Qt.UserRole,item['id'])
                node.setSizeHint(0,CardSize(config))
                nodes[item['id']] = node
            for item in window.controller.data['orders']:
                node = nodes[item['id']]
                parent = nodes.get(item.get('parent_id'))
                if parent:
                    parent.addChild(node)
                else:
                    self.tree.addTopLevelItem(node)
            for item in window.controller.data['orders']:
                node = nodes[item['id']]
                card = Card(window,self.group,item)
                self.cards[item['id']] = card
                self.tree.setItemWidget(node,0,card)
                node.setExpanded(item['expanded'])
        else:
            position = self.scroll.verticalScrollBar().value()
            old = self.scroll.takeWidget()
            if old:
                old.deleteLater()
            container = DropList(window,self.group,self.scroll)
            container.setObjectName("listContent")
            container.setAttribute(Qt.WA_StyledBackground,True)
            container.setStyleSheet(f"QWidget#listContent {{background:{panel_colors(config,self.group)[0]};}}")
            layout = QVBoxLayout(container)
            layout.setContentsMargins(0,0,0,0)
            layout.setSpacing(config.get('spacing'))
            items = window.controller.data[self.group]
            if self.group == 'text_blocks':
                items = [x for x in items if x['order_id'] == window.controller.selected]
                self.plus.setEnabled(window.controller.selected is not None and window.controller.active)
            else:
                self.plus.setEnabled(window.controller.active)
            if not items:
                hint = QLabel(tr('请先选择条例') if self.group == 'text_blocks' and not window.controller.selected else tr('点击右上角 ＋ 添加卡片'))
                bind(hint,'text',hint.text())
                hint.setWordWrap(True)
                hint.setAlignment(Qt.AlignCenter)
                hint.setStyleSheet('font-size:11pt; padding:20px 4px;')
                layout.addWidget(hint)
            for item in items:
                card = Card(window,self.group,item)
                self.cards[item['id']] = card
                container.cards.append(card)
                layout.addWidget(card)
            layout.addStretch(1)
            self.scroll.setWidget(container)
            QTimer.singleShot(0,lambda:self.scroll.verticalScrollBar().setValue(position))

    def replace_card(self,ident):
        old = self.cards.get(ident)
        item = self.window_ref.controller.item(self.group,ident)
        if old is None or item is None:
            return
        card = Card(self.window_ref,self.group,item)
        self.cards[ident] = card
        if self.group == 'orders':
            self.tree.setItemWidget(self.nodes[ident],0,card)
        else:
            container = self.scroll.widget()
            container.layout().replaceWidget(old,card)
            container.cards[container.cards.index(old)] = card
            old.hide()
            old.deleteLater()


def CardSize(config):
    from PySide6.QtCore import QSize
    return QSize(100,header_height(config)+8+config.get("spacing"))
