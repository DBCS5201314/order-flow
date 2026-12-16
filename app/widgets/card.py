import json
import math
from PySide6.QtCore import Qt, Signal, QMimeData, QPoint, QSize, QEvent, QRectF, QPointF, QTimer
from PySide6.QtGui import QDrag, QFont, QKeySequence, QPainter, QColor, QTextCursor, QPen, QTextOption, QWheelEvent
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel, QToolButton,
    QLineEdit, QPlainTextEdit, QApplication, QSizeGrip, QMenu)
from app.themes.palette import palette, contrast, card_style, header_height, mix
from app.services.i18n import tr, bind
from app.models.document import MIN_EDITOR_HEIGHT, MAX_EDITOR_HEIGHT

MIME = 'application/x-order-flow-card'
# Auto height is not a saved manual height. Ordinary cards expand fully; keep
# an extreme safety bound below QWidget's geometry limit for pathological input.
MAX_AUTO_EDITOR_HEIGHT = 1_000_000


class Plus(QToolButton):
    remove = Signal()

    def __init__(self):
        super().__init__()
        self.setText('＋')
        self.right_pressed=False
        self.setFocusPolicy(Qt.NoFocus)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.right_pressed=True
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button()!=Qt.RightButton:
            return super().mouseReleaseEvent(event)
        armed=self.right_pressed
        self.right_pressed=False
        event.accept()
        if armed and self.rect().contains(event.position().toPoint()):
            self.remove.emit()

    def contextMenuEvent(self, event):
        event.accept()


class Handle(QLabel):
    def __init__(self, group, ident, parent, color, ink):
        super().__init__('', parent)
        self.group, self.ident = group, ident
        self.color, self.ink = color, ink
        self.origin = None
        self.setFixedSize(24,30)
        self._hovered = False
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.OpenHandCursor)
        bind(self,'toolTip','仅拖动六点手柄可排序；条例只允许同级排序')

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # Use the same fill, border and hover treatment as the card's +/arrow.
        pressed = self.origin is not None
        fill = mix(self.color,self.ink,.16 if pressed else .10) if (pressed or self._hovered) else self.color
        border = self.ink if (pressed or self._hovered) else mix(self.color,self.ink,.22)
        painter.setPen(QPen(QColor(border),1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(QRectF(.5,.5,23,29),6,6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self.ink if (pressed or self._hovered) else mix(self.color,self.ink,.78)))
        for x in (9,15):
            for y in (9,15,21):
                painter.drawEllipse(QPointF(x,y),1.2,1.2)

    def enterEvent(self,event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self,event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.origin = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.origin is not None and event.buttons() & Qt.LeftButton and (event.position().toPoint()-self.origin).manhattanLength() >= QApplication.startDragDistance():
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(MIME, json.dumps([self.group,self.ident,self.window().session.recovery_key]).encode())
            drag.setMimeData(mime)
            drag.setPixmap(self.parentWidget().grab())
            drag.exec(Qt.MoveAction)
            self.origin = None
            self.setCursor(Qt.OpenHandCursor)
            self.update()

    def mouseReleaseEvent(self, event):
        self.origin = None
        self.setCursor(Qt.OpenHandCursor)
        self.update()
        super().mouseReleaseEvent(event)


class NameLabel(QLabel):
    rename = Signal()
    select = Signal(object)

    def __init__(self, text):
        super().__init__()
        self.full = text
        self.setMinimumWidth(20)
        self.setAlignment(Qt.AlignCenter)
        self.setToolTip(text)
        self.setTextInteractionFlags(Qt.NoTextInteraction)

    def resizeEvent(self, event):
        self.setText(self.fontMetrics().elidedText(self.full, Qt.ElideRight, self.width()))
        super().resizeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.select.emit(event.modifiers())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.rename.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class Editor(QPlainTextEdit):
    """Route text and menu undo through the same document history as structural edits."""
    def __init__(self, card):
        super().__init__()
        self.card = card
        self.setUndoRedoEnabled(False)
        self.setMouseTracking(True)
        self.horizontalScrollBar().valueChanged.connect(self._keep_horizontal_origin)
        self.cursorPositionChanged.connect(lambda:self.card.window_ref.network.position_changed(self.card))
        self.selectionChanged.connect(lambda:self.card.window_ref.network.position_changed(self.card))

    def apply_typography(self,config,p):
        self.setFont(QFont(config.get('body_font'),config.get('body_size')))
        self.setStyleSheet(f'background:{p["editor"]}; color:{p["ink"]}; border:0; font-family:"{config.get("body_font")}"; font-size:{config.get("body_size")}pt;')

    def _keep_horizontal_origin(self,value):
        # Qt can report a few pixels of horizontal range for wrapped text on
        # Windows. Keep the view at its origin without rewriting Qt's range or
        # invalidating the text layout. The second signal has value 0 and stops.
        if value:
            self.horizontalScrollBar().setValue(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Changing our own height is the result of fitting, not a new input.
        if event.size().width() != event.oldSize().width():
            self.card.schedule_height()

    def wheelEvent(self, event):
        angle=event.angleDelta();pixels=event.pixelDelta()
        if (abs(angle.x())>abs(angle.y()) or abs(pixels.x())>abs(pixels.y())
                or event.modifiers() & Qt.ShiftModifier):
            event.accept()
            return
        if self.verticalScrollBarPolicy()!=Qt.ScrollBarAlwaysOff and self.verticalScrollBar().maximum()>0:
            super().wheelEvent(event)
            if event.isAccepted():return
        # A fully expanded editor has no inner range. Forward wheel input to
        # the column explicitly instead of letting QPlainTextEdit swallow it.
        pane=self.card.window_ref.panes[self.card.group]
        viewport=pane.scroll.viewport()
        position=QPointF(viewport.mapFromGlobal(event.globalPosition().toPoint()))
        forwarded=QWheelEvent(position,event.globalPosition(),QPoint(0,pixels.y()),QPoint(0,angle.y()),
            event.buttons(),event.modifiers(),event.phase(),event.inverted())
        QApplication.sendEvent(viewport,forwarded)
        event.accept()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Undo):
            self.card.controller.undo()
            return
        if event.matches(QKeySequence.Redo):
            self.card.controller.undo(True)
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction(tr('撤销'), lambda:self.card.controller.undo())
        menu.addAction(tr('重做'), lambda:self.card.controller.undo(True))
        menu.addSeparator()
        for title, call in [(tr('复制'),self.copy),(tr('剪切'),self.cut),(tr('粘贴'),self.paste),(tr('全选'),self.selectAll)]:
            menu.addAction(title, call)
        menu.exec(event.globalPos())

    def focusOutEvent(self, event):
        self.card.controller.history.barrier()
        self.card.window_ref.network.release_later(self.card.session,self.card.group,self.card.ident)
        super().focusOutEvent(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        net=self.card.window_ref.network
        if self.card.session is not net.session or not net.show_positions:return
        painter=QPainter(self.viewport())
        painter.setFont(QFont(self.font().family(),9))
        for ident,position in net.presences.items():
            if ident==net.ident or position.get('group')!=self.card.group or position.get('card')!=self.card.ident:continue
            member=net.members.get(ident)
            if not member:continue
            cursor=QTextCursor(self.document());limit=self.document().characterCount()-1
            anchor=position.get('anchor',0);at=position.get('cursor',0)
            if type(anchor) is not int or type(at) is not int:continue
            cursor.setPosition(max(0,min(at,limit)))
            rect=self.cursorRect(cursor)
            if not self.viewport().rect().intersects(rect):continue
            color=QColor(member['color']);painter.setPen(QPen(color,2));painter.drawLine(rect.topLeft(),rect.bottomLeft())
            text=member['name'];width=painter.fontMetrics().horizontalAdvance(text)+10
            x=max(0,min(rect.x(),self.viewport().width()-width));y=max(0,rect.y()-19)
            painter.fillRect(x,y,width,19,color);painter.setPen(QColor('white'));painter.drawText(x+5,y+14,text)
            mouse=position.get('mouse')
            if type(mouse) is int:
                cursor.setPosition(max(0,min(mouse,limit)));pointer=self.cursorRect(cursor).topLeft()
                painter.setPen(QPen(color,2))
                painter.drawLine(pointer,pointer+QPoint(0,12));painter.drawLine(pointer,pointer+QPoint(9,8));painter.drawLine(pointer+QPoint(0,12),pointer+QPoint(9,8))

    def mouseMoveEvent(self,event):
        super().mouseMoveEvent(event)
        self.card.window_ref.network.mouse_position(self.card,event.position().toPoint())


class HeightGrip(QLabel):
    def __init__(self, card):
        super().__init__('⋯', card)
        self.card = card
        self.start = None
        bind(self,'toolTip','⋯ 上下拖动调整正文高度；双击恢复自动高度')
        self.setFixedHeight(18)
        self.setAlignment(Qt.AlignRight)
        self.setCursor(Qt.SizeVerCursor)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        self.start = (event.globalPosition().y(), self.card.editor.height())
        self.card.editor.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.grabMouse()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.start and event.buttons() & Qt.LeftButton:
            height = max(self.card.minimum_editor_height(),min(MAX_EDITOR_HEIGHT,int(self.start[1]+event.globalPosition().y()-self.start[0])))
            self.card.editor.setFixedHeight(height)
            self.card.set_height(height)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.start is not None:
            original_height = self.start[1]
            self.start = None
            if QWidget.mouseGrabber() is self:
                self.releaseMouse()
            if self.card.editor.height() != original_height:
                self.card.controller.update(self.card.group,self.card.ident,'editor_height',self.card.editor.height())
            self.card.schedule_height()
            event.accept()

    def event(self, event):
        if event.type() == QEvent.UngrabMouse and self.start is not None:
            # A window switch/cancel must not leave auto sizing disabled forever.
            original_height = self.start[1]
            self.start = None
            self.card.editor.setFixedHeight(original_height)
            self.card.set_height(original_height)
            self.card.schedule_height()
        return super().event(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        self.start = None
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()
        self.card.controller.update(self.card.group,self.card.ident,'editor_height',None)
        self.card.reset_auto_height()
        event.accept()


class Card(QWidget):
    def __init__(self, window, group, item, *, has_children=None):
        super().__init__()
        self.window_ref, self.group, self.ident = window, group, item['id']
        self.controller = window.controller
        self.session = window.session
        self.setObjectName('card')
        self.setAttribute(Qt.WA_StyledBackground,True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.editor = None
        self.height_timer = QTimer(self)
        self.height_timer.setSingleShot(True)
        self.height_timer.setInterval(16)
        self.height_timer.timeout.connect(self.fit_editor_height)
        self._fitting_height = False
        self._height_signature = None
        self._hovered = False
        config = window.config
        p = palette(config)
        color = item.get('color',p['card'])
        ink = contrast(color) if 'color' in item else p['text']
        selected = window.selected_card == (group,self.ident) or (group == 'orders' and window.controller.selected == self.ident)
        self.setStyleSheet(self.card_css(color,selected))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2,2,2,2)
        layout.setSpacing(0)
        self.header = QWidget()
        self.header.setFixedHeight(header_height(config))
        row = QHBoxLayout(self.header)
        row.setContentsMargins(6,2,6,2)
        row.setSpacing(2)
        self.handle = Handle(group,self.ident,self.header,color,ink)
        self.label = NameLabel(item['name'])
        self.unread_label = QLabel('●')
        self.unread_label.setStyleSheet('color:'+palette(config)['button']+';font-size:10pt;')
        self.unread_label.hide()
        self.presence_label = QLabel('')
        self.presence_label.setTextFormat(Qt.PlainText)
        self.presence_label.setMaximumWidth(90)
        self.presence_label.hide()
        self.label.setFont(QFont(config.get('title_font'),config.get('title_size')))
        self.label.setStyleSheet(f'color:{ink}; font-family:"{config.get("title_font")}"; font-size:{config.get("title_size")}pt;')
        self.label.select.connect(self.select)
        self.label.rename.connect(self.rename)
        self.name_edit = QLineEdit(item['name'])
        self.name_edit.setAlignment(Qt.AlignCenter)
        self.name_edit.hide()
        self.name_edit.installEventFilter(self)
        self.name_edit.editingFinished.connect(self.finish_rename)
        self.plus = Plus()
        self.plus.setFixedSize(30,30)
        self.plus.setStyleSheet(f"QToolButton {{color:{ink}; background:transparent; border:1px solid {mix(color,ink,.22)}; font-size:16pt; padding:0;}} QToolButton:hover {{background:{mix(color,ink,.10)}; border:1px solid {ink};}}")
        def confirm_delete():
            if window.session is self.session:
                window.delete_card(group,self.ident,require_confirmation=True)
        if group=='orders':
            hint='左键添加子条例，右键确认删除当前条例及其内容'
        elif group=='notes':
            hint='左键在下方插入便签，右键确认删除此便签'
        elif item.get('of_image'):
            hint='左键在下方插入文本框，右键确认删除此图片'
        elif item.get('of_table'):
            hint='左键在下方插入文本框，右键确认删除此表格'
        else:
            hint='左键在下方插入文本框，右键确认删除此文本框'
        self.plus.clicked.connect(lambda:window.add_card(group,self.ident))
        self.plus.remove.connect(confirm_delete)
        bind(self.plus,'toolTip',hint)
        bind(self.plus,'accessibleName',hint)
        self.arrow = QToolButton()
        self.arrow.setArrowType(Qt.DownArrow if item['expanded'] else Qt.RightArrow)
        self.arrow.setFixedSize(30,30)
        self.arrow.setStyleSheet(self.plus.styleSheet())
        self.arrow.setFocusPolicy(Qt.NoFocus)
        bind(self.arrow,'toolTip','展开 / 收起')
        self.arrow.clicked.connect(lambda:self.controller.expand(group,self.ident,not self.controller.item(group,self.ident)['expanded']))
        if group == 'orders':
            if has_children is None:
                has_children = any(x.get('parent_id') == self.ident for x in self.controller.data['orders'])
            self.arrow.setEnabled(has_children)
        for widget, stretch in [(self.handle,0),(self.label,1),(self.name_edit,1),(self.unread_label,0),(self.presence_label,0),(self.plus,0),(self.arrow,0)]:
            row.addWidget(widget,stretch,Qt.AlignVCenter)
        layout.addWidget(self.header)
        grid_data=None
        if group=='text_blocks' and item.get('of_table') is True:
            from app.views.local_tools import Grid,edit_grid,grid_rows
            try:grid_data=grid_rows(item['content'])
            except ValueError:pass
        if group=='text_blocks' and item.get('of_image') is True and item['expanded']:
            from app.views.transfer import image_card
            image_card(self,item,layout,header_height(config))
        elif grid_data and item['expanded']:
            self.grid=Grid(grid_data,False,self)
            self.grid.setStyleSheet(f'QTableWidget {{background:{p["editor"]}; color:{p["ink"]}; border:0;}} QHeaderView::section {{background:{color}; color:{ink};padding:4px;}}')
            self.grid.setFixedHeight(min(285,40+max(1,len(grid_data)-1)*self.grid.verticalHeader().defaultSectionSize()))
            self.edit_table=QToolButton()
            self.edit_table.setText(tr('放大编辑'))
            self.edit_table.setStyleSheet(f'color:{ink}; background:transparent; border:0; padding:2px;')
            self.edit_table.clicked.connect(lambda:window.safe(lambda:edit_grid(window,self.ident)))
            layout.addWidget(self.grid)
            layout.addWidget(self.edit_table,0,Qt.AlignHCenter)
            self.fit_grid()
        elif group != 'orders' and item['expanded']:
            self.editor = Editor(self)
            self.editor.document().setDocumentMargin(2)
            self.editor.setLineWrapMode(QPlainTextEdit.WidgetWidth)
            self.editor.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
            self.editor.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.editor.setPlainText(item['content'])
            self.editor.apply_typography(config,p)
            if 'editor_height' not in item:
                self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            height = max(self.minimum_editor_height(),item.get('editor_height',2*self.editor.fontMetrics().lineSpacing()+12))
            self.editor.setFixedHeight(height)
            layout.addWidget(self.editor)
            self.grip = HeightGrip(self)
            self.grip.setStyleSheet(f'color:{ink}; font-size:9pt;')
            layout.addWidget(self.grip)
            self.editor.textChanged.connect(self.content_changed)
            self.editor.document().documentLayout().documentSizeChanged.connect(self.schedule_height)
            self.editor.installEventFilter(self)
            self.set_height(height)
            self.schedule_height()
            state = window.editor_states.get((group,self.ident))
            if state:
                cursor = self.editor.textCursor()
                limit = self.editor.document().characterCount()-1
                if len(state)>2:
                    cursor.setPosition(min(state[2],limit))
                cursor.setPosition(min(state[0],limit),QTextCursor.KeepAnchor if len(state)>2 else QTextCursor.MoveAnchor)
                self.editor.setTextCursor(cursor)
                self.editor.verticalScrollBar().setValue(state[1])
        else:
            self.setFixedHeight(header_height(config)+8)
        window.network.configure_card(self)

    def fit_grid(self):
        self.setFixedHeight(header_height(self.window_ref.config)+self.grid.height()+self.edit_table.sizeHint().height()+12)

    def card_css(self,color,selected):
        w=self.window_ref
        selected=selected or (self.group==self.session.selected_card[0] and self.ident in self.session.marked)
        style=card_style(w.config,color,selected,self._hovered)
        if w.clips.source is self.session and (self.group,self.ident) in w.clips.cut_ids:
            style=style.replace('2px solid','2px dashed')
        return style

    def repaint_style(self):
        item = self.controller.item(self.group,self.ident)
        if item is None:
            return
        selected = self.window_ref.selected_card == (self.group,self.ident) or (self.group == 'orders' and self.controller.selected == self.ident)
        style = self.card_css(item.get('color',palette(self.window_ref.config)['card']),selected)
        if style != self.styleSheet():
            self.setStyleSheet(style)

    def enterEvent(self,event):
        self._hovered = True
        self.repaint_style()
        super().enterEvent(event)

    def leaveEvent(self,event):
        self._hovered = False
        self.repaint_style()
        super().leaveEvent(event)

    def content_changed(self):
        if self.session.closed:
            return
        from app.services.plain_text import preserve_edit
        original = self.controller.item(self.group,self.ident)['content']
        text = preserve_edit(original,self.editor.toPlainText())
        self.controller.update(self.group,self.ident,'content',text)
        self.schedule_height()

    def refresh_body_font(self,config,colors):
        if self.editor is None:return
        item=self.controller.item(self.group,self.ident)
        if not item:return
        self.editor.apply_typography(config,colors)
        if 'editor_height' in item:
            height=max(self.minimum_editor_height(),item['editor_height'])
            self.editor.setFixedHeight(height)
            self.set_height(height)
        else:
            self.schedule_height()

    def reset_auto_height(self):
        # Explicit user action: consume any queued fit now. A subsequent
        # viewport width change still schedules the usual coalesced pass.
        self.height_timer.stop()
        self._height_signature = None
        self.fit_editor_height()

    def schedule_height(self, *args):
        if self.editor is None or self._fitting_height or self.session.closed:
            return
        # Leave the event loop time for paint/input and coalesce repeated layout
        # notifications. Never restart a zero-delay timer from its own fitting.
        if not self.height_timer.isActive():
            self.height_timer.start()

    def height_signature(self):
        document = self.editor.document()
        return (document.revision(),self.editor.viewport().width(),self.editor.font().toString(),
                self.editor.lineWrapMode(),self.editor.verticalScrollBarPolicy(),
                document.defaultFont().toString(),document.documentMargin(),self.editor.frameWidth(),
                self.editor.tabStopDistance(),self.editor.logicalDpiX(),self.editor.logicalDpiY(),
                self.editor.devicePixelRatioF())

    def natural_editor_height(self):
        document = self.editor.document()
        layout = document.documentLayout()
        block = document.begin()
        pixels = 0
        padding = 2*(document.documentMargin()+self.editor.frameWidth())+2
        while block.isValid():
            pixels += layout.blockBoundingRect(block).height()
            if pixels > MAX_AUTO_EDITOR_HEIGHT+document.documentMargin():
                return MAX_AUTO_EDITOR_HEIGHT+1+padding
            block = block.next()
        pixels -= document.documentMargin()
        if not self.editor.toPlainText():
            pixels *= 2
        return math.ceil(pixels+padding)

    def fit_editor_height(self):
        if self.editor is None or self.session.closed or self.grip.start is not None or self._fitting_height:
            return
        item = self.controller.item(self.group,self.ident)
        if item and 'editor_height' not in item:
            if self._height_signature == self.height_signature():
                return
            self._fitting_height = True
            try:
                # Resolve wrapping without a temporary vertical scrollbar first.
                # Auto-sized cards expand to the full text. Only pathological
                # content hitting QWidget safety bounds needs an inner track.
                self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                natural = self.natural_editor_height()
                if natural > MAX_AUTO_EDITOR_HEIGHT:
                    self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
                    natural = self.natural_editor_height()
                measured = self.height_signature()
                height = max(self.minimum_editor_height(),min(MAX_AUTO_EDITOR_HEIGHT,natural))
                if height != self.editor.height():
                    self.editor.setFixedHeight(height)
                    self.set_height(height)
                self._height_signature = measured
            finally:
                self._fitting_height = False
            # An outer column scrollbar can change the width after fitting.
            # Only that genuinely new input requires another pass.
            if self._height_signature != self.height_signature():
                self.schedule_height()

    def minimum_editor_height(self):
        lines = 2 if not self.editor.toPlainText() else 1
        line_height = self.editor.fontMetrics().height()
        block = self.editor.document().begin()
        layout = block.layout()
        if layout.lineCount():
            line_height = max(line_height,layout.lineAt(0).height())
        padding = 2*(self.editor.document().documentMargin()+self.editor.frameWidth())+2
        return max(MIN_EDITOR_HEIGHT,math.ceil(lines*line_height+padding))

    def set_height(self, height):
        self.setFixedHeight(header_height(self.window_ref.config)+height+22)

    def mousePressEvent(self,event):
        if event.button() == Qt.LeftButton:
            self.select(event.modifiers())
        super().mousePressEvent(event)

    def select(self,modifiers=Qt.NoModifier):
        if self.session is not self.window_ref.session or self.session.closed:
            return
        self.window_ref.network.mark_read(self.group,self.ident)
        self.setFocus()
        self.window_ref.clips.choose(self.group,self.ident,modifiers)

    def rename(self):
        if not self.window_ref.network.acquire(self,rename=True):return
        self.select()
        self.label.hide()
        self.name_edit.setText(self.controller.item(self.group,self.ident)['name'])
        self.name_edit.show()
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    def finish_rename(self):
        if not self.name_edit.isVisible():
            return
        value = self.name_edit.text()
        self.name_edit.hide()
        self.label.show()
        self.controller.update(self.group,self.ident,'name',value)
        value = self.controller.item(self.group,self.ident)['name']
        self.label.full = value
        self.label.setToolTip(value)
        self.label.setText(self.label.fontMetrics().elidedText(value,Qt.ElideRight,self.label.width()))
        self.window_ref.network.release_later(self.session,self.group,self.ident)

    def eventFilter(self, obj, event):
        if obj == self.name_edit and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.name_edit.hide()
            self.label.show()
            return True
        if obj == self.editor and event.type() in (QEvent.FocusIn,QEvent.MouseButtonPress):
            self.window_ref.network.mark_read(self.group,self.ident)
        if obj == self.editor and event.type() == QEvent.FocusIn:
            self.window_ref.clear_other_selections(self)
            self.window_ref.session.marked.clear()
            self.window_ref.selected_card = (self.group,self.ident)
            self.window_ref.refresh_selection()
            self.window_ref.network.acquire(self)
        return super().eventFilter(obj,event)

    def contextMenuEvent(self, event):
        self.window_ref.card_menu(self.group,self.ident,event.globalPos())
        event.accept()

    def keyPressEvent(self,event):
        if event.key() == Qt.Key_F2:
            self.rename()
        elif event.key() == Qt.Key_Delete:
            self.window_ref.delete_selected()
        else:
            super().keyPressEvent(event)
