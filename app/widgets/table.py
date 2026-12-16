"""Rectangular clipboard operations shared by the inline and enlarged table."""
import csv
import io
from html.parser import HTMLParser
from PySide6.QtCore import Qt, QEvent, QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHeaderView, QMenu,
    QMessageBox, QPlainTextEdit, QTableWidget, QTableWidgetItem)
from app.models.document import DocumentError
from app.services.i18n import tr
from app.storage.structured import grid_rows, grid_text


def check_size(height, width):
    if not (1 <= height <= 10001 and 1 <= width <= 100 and (height+1)*width <= 50000):
        raise DocumentError(tr('表格过大'))


class ClipboardTable(HTMLParser):
    """Read a simple HTML table as text only. No resource loading."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = None
        self.active = self.finished = False

    def handle_starttag(self, tag, attrs):
        if self.finished:
            return
        if tag == 'table':
            self.active = True
        if not self.active:
            return
        if tag == 'tr':
            check_size(len(self.rows)+1, 1)
            self.rows.append([])
        elif tag in ('td','th') and self.rows:
            self.cell = []
        elif tag == 'br' and self.cell is not None:
            self.cell.append('\n')

    def handle_endtag(self, tag):
        if tag == 'table':
            self.active = False
            self.finished = True
        if tag in ('td','th') and self.cell is not None:
            check_size(len(self.rows),len(self.rows[-1])+1)
            self.rows[-1].append(''.join(self.cell))
            self.cell = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def clipboard_rows(mime):
    if mime is None:return []
    text = mime.text()
    if mime.hasHtml() and '\t' not in text:
        parser = ClipboardTable()
        parser.feed(mime.html())
        if parser.rows and all(parser.rows):
            return parser.rows
    if not text:
        return []
    if text.lstrip().startswith('|'):
        rows = grid_rows(text.strip())
        if rows:
            return rows
    if '\t' not in text and '\n' not in text and '\r' not in text and not text.startswith('"""'):
        return [[text]]
    rows = []
    for row in csv.reader(io.StringIO(text,newline=''),delimiter='\t'):
        check_size(len(rows)+1,len(row) or 1)
        rows.append(row or [''])
    return rows


class Grid(QTableWidget):
    def __init__(self, rows, editable, card=None):
        super().__init__()
        self.card = card
        self.inline = not editable
        self.cell_editor = None
        self.undo_stack = []
        self.redo_stack = []
        self.setSelectionMode(QAbstractItemView.ContiguousSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        header.setVisible(self.inline)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setDefaultSectionSize(135 if self.inline else 155)
        header.setStretchLastSection(self.inline)
        self.set_rows(rows)
        self.cellDoubleClicked.connect(self.begin_cell)
        self.itemChanged.connect(self._item_changed)

    def _item_changed(self,item):
        self._rows[item.row()][item.column()]=item.text()

    def set_rows(self, rows):
        check_size(len(rows),len(rows[0]))
        with QSignalBlocker(self):
            self.setRowCount(len(rows))
            self.setColumnCount(len(rows[0]))
            for i,row in enumerate(rows):
                for j,value in enumerate(row):
                    item = self.item(i,j)
                    if item is None:
                        self.setItem(i,j,QTableWidgetItem(value))
                    elif item.text()!=value:
                        item.setText(value)
            # Keep a view-local snapshot, never shared with undo or the document.
            self._rows=[list(row) for row in rows]
            if self.inline:
                self.setHorizontalHeaderLabels(rows[0])
                self.hideRow(0)
                self.setFixedHeight(min(285,40+max(1,len(rows)-1)*self.verticalHeader().defaultSectionSize()))
                if self.card and hasattr(self.card,'edit_table'):
                    self.card.fit_grid()

    def values(self):
        return [row.copy() for row in self._rows]

    def bounds(self):
        ranges = self.selectedRanges()
        if ranges:
            r = ranges[0]
            return max(int(self.inline),r.topRow()), r.leftColumn(), r.bottomRow(), r.rightColumn()
        i,j = max(int(self.inline),self.currentRow()),max(0,self.currentColumn())
        return i,j,i,j

    def copy(self, markdown=False):
        r,c,b,d = self.bounds()
        rows = [row[c:d+1] for row in self._rows[r:b+1]]
        if not rows:
            return
        if markdown:
            if self.inline:
                rows.insert(0,self._rows[0][c:d+1])
            text = grid_text(rows)
        else:
            stream = io.StringIO(newline='')
            csv.writer(stream,delimiter='\t',lineterminator='\r\n').writerows(rows)
            text = stream.getvalue()[:-2]
        QApplication.clipboard().setText(text)

    def request(self, action):
        if not self.inline:
            action()
        elif self.card:
            from app.views.table_edit import with_table_lock
            with_table_lock(self.card.window_ref,self.card.ident,action,origin=self)

    def release(self):
        if self.card:
            self.card.window_ref.network.finish_table(self.card.session,self.card.ident)

    def apply_rows(self, rows, changed_cell=None):
        previous = self._rows
        if rows == previous:
            return
        check_size(len(rows),len(rows[0]))
        if self.card:
            from app.views.table_edit import save_cells
            save_cells(self.card.window_ref,self.card.session,self.card.ident,rows)
        else:
            self.undo_stack.append(self.values())
            del self.undo_stack[:-30]
            self.redo_stack.clear()
        if changed_cell is None:
            self.set_rows(rows)
        else:
            r,c=changed_cell
            self.item(r,c).setText(rows[r][c])
            self._rows[r][c]=rows[r][c]

    def history_step(self, redo):
        if self.card:
            self.card.controller.undo(redo)
            return
        source,target = (self.redo_stack,self.undo_stack) if redo else (self.undo_stack,self.redo_stack)
        if source:
            target.append(self.values())
            self.set_rows(source.pop())

    def mutate(self, kind):
        self.finish_cell()
        r,c,b,d = self.bounds()
        try:
            cells = clipboard_rows(QApplication.clipboard().mimeData()) if kind=='paste' else None
        except (ValueError,csv.Error) as exc:
            QMessageBox.warning(self,'Order Flow',str(exc))
            return
        if kind=='paste' and not cells:
            return
        def perform():
            rows = self.values()
            width = len(rows[0])
            if kind=='paste':
                width = max(width,c+max(map(len,cells)))
                height = max(len(rows),r+len(cells))
                check_size(height,width)
                for row in rows:
                    row.extend(['']*(width-len(row)))
                rows.extend([['']*width for _ in range(height-len(rows))])
                for i,values in enumerate(cells,r):
                    rows[i][c:c+len(values)] = values
            elif kind in ('cut','clear'):
                if kind=='cut':
                    self.copy()
                for row in rows[r:b+1]:
                    row[c:d+1] = ['']*(d-c+1)
            elif kind in ('above','below','row'):
                rows.insert({'above':max(1,r),'below':b+1,'row':len(rows)}[kind],['']*width)
            elif kind in ('left','right','column'):
                for row in rows:
                    row.insert({'left':c,'right':d+1,'column':width}[kind],'')
            elif kind=='drop_row':
                del rows[max(1,r):b+1]
            elif kind=='drop_column' and d-c+1 < width:
                for row in rows:
                    del row[c:d+1]
            self.apply_rows(rows)
        if self.inline:
            self.request(perform)
        else:
            try:perform()
            except ValueError as exc:QMessageBox.warning(self,'Order Flow',str(exc))

    def begin_cell(self, row, column, initial=None):
        if row<int(self.inline) or column<0 or self.cell_editor is not None:
            return
        def begin():
            if row>=self.rowCount() or column>=self.columnCount():
                return False
            self.setCurrentCell(row,column)
            editor=QPlainTextEdit()
            editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            editor.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            editor.document().setDocumentMargin(1)
            editor.setPlainText(self.item(row,column).text() if initial is None else initial)
            if initial is None:
                editor.selectAll()
            else:
                editor.moveCursor(editor.textCursor().MoveOperation.End)
            self.cell_editor=(editor,row,column)
            self.setCellWidget(row,column,editor)
            editor.installEventFilter(self)
            editor.setFocus()
            return True
        self.request(begin)

    def finish_cell(self, commit=True):
        if self.cell_editor is None:
            return
        editor,r,c=self.cell_editor
        self.cell_editor=None
        editor.removeEventFilter(self)
        value=editor.toPlainText()
        self.removeCellWidget(r,c)
        try:
            if commit and r<self.rowCount() and c<self.columnCount():
                if self._rows[r][c]!=value:
                    rows=self.values()
                    rows[r][c]=value
                    self.apply_rows(rows,(r,c))
        except ValueError as exc:
            if self.card:self.card.window_ref.network.notice(str(exc))
            else:QMessageBox.warning(self,'Order Flow',str(exc))
        finally:
            self.release()

    def interrupted(self):
        # Keep an unsent cell available for manual copying without writing it
        # into an authoritative snapshot or granting export permission.
        if not self.cell_editor:return
        editor,row,col=self.cell_editor
        text=editor.toPlainText()
        changed=text!=self.item(row,col).text()
        self.finish_cell(False)
        if changed:
            from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel
            dlg=QDialog(self.card.window_ref)
            dlg.setAttribute(Qt.WA_DeleteOnClose)
            dlg.setWindowTitle(tr('单元格修改未同步'))
            layout=QVBoxLayout(dlg)
            layout.addWidget(QLabel(tr('编辑权已失效。请复制下面的内容后关闭。')))
            draft=QPlainTextEdit()
            draft.setReadOnly(True)
            draft.setPlainText(text)
            layout.addWidget(draft)
            dlg.show()

    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        # The cell editor and context menu still operate on this selection.
        # In the enlarged dialog, toolbar buttons also need the range.
        if self.inline and self.cell_editor is None and event.reason()!=Qt.PopupFocusReason:
            self.clearSelection()

    def hideEvent(self,event):
        if self.card and self.cell_editor:
            self.finish_cell()
        if self.inline:self.clearSelection()
        super().hideEvent(event)

    def eventFilter(self,obj,event):
        if getattr(self,'cell_editor',None) and obj is self.cell_editor[0]:
            if event.type()==QEvent.FocusOut and event.reason()!=Qt.PopupFocusReason:
                self.finish_cell()
                if self.inline:self.clearSelection()
            elif event.type()==QEvent.KeyPress:
                k=event.key()
                if k in (Qt.Key_Return,Qt.Key_Enter) and event.modifiers() & Qt.AltModifier:
                    obj.insertPlainText('\n')
                    return True
                if k in (Qt.Key_Escape,Qt.Key_Tab,Qt.Key_Backtab,Qt.Key_Return,Qt.Key_Enter):
                    _,r,c=self.cell_editor
                    self.finish_cell(k!=Qt.Key_Escape)
                    self.setFocus()
                    if k in (Qt.Key_Return,Qt.Key_Enter):r+=1
                    if k==Qt.Key_Tab:c+=1
                    if k==Qt.Key_Backtab:c-=1
                    self.setCurrentCell(min(r,self.rowCount()-1),max(0,min(c,self.columnCount()-1)))
                    return True
        return super().eventFilter(obj,event)

    def event(self,event):
        if event.type()==QEvent.ShortcutOverride and event.key() in (Qt.Key_F2,Qt.Key_Delete):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self,event):
        if event.matches(QKeySequence.Copy):self.copy()
        elif event.matches(QKeySequence.Cut):self.mutate('cut')
        elif event.matches(QKeySequence.Paste):self.mutate('paste')
        elif event.matches(QKeySequence.Undo):self.history_step(False)
        elif event.matches(QKeySequence.Redo):self.history_step(True)
        elif event.key()==Qt.Key_Delete:self.mutate('clear')
        elif event.key() in (Qt.Key_F2,Qt.Key_Return,Qt.Key_Enter):
            self.begin_cell(self.currentRow(),self.currentColumn())
        elif event.text().isprintable() and event.text() and not event.modifiers() & (Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier):
            self.begin_cell(self.currentRow(),self.currentColumn(),event.text())
        else:super().keyPressEvent(event)

    def contextMenuEvent(self,event):
        menu=QMenu(self)
        for label,action in [('复制',lambda:self.copy()),('复制为 Markdown',lambda:self.copy(True)),
                             ('剪切','cut'),('粘贴','paste'),('清空内容','clear'),
                             ('在上方插入行','above'),('在下方插入行','below'),
                             ('在左侧插入列','left'),('在右侧插入列','right'),
                             ('删除行','drop_row'),('删除列','drop_column'),
                             ('自动调整列宽',self.resizeColumnsToContents)]:
            if action in ('cut','above','drop_row'):menu.addSeparator()
            menu.addAction(tr(label),action if callable(action) else lambda checked=False,k=action:self.mutate(k))
        menu.exec(event.globalPos())
        menu.deleteLater()
