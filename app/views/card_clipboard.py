"""Route card operations separately from text and spreadsheet editing."""
from copy import deepcopy
import csv
import base64
import json
from PySide6.QtCore import QObject,QTimer,Qt,QMimeData,QByteArray,QBuffer,QIODevice
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QApplication,QMessageBox,QPlainTextEdit,QLineEdit,
    QTableWidget,QMenu)
from app.controllers.fragments import (GROUPS,ORDERS,TEXT,NOTES,collect,primary,roots,
    portable,remove,insert,outline,readable,validate_fragment)
from app.models.document import DocumentError,uid,validate
from app.services.i18n import tr
from app.storage.structured import grid_text
from app.storage.toml_store import MAX_FILE_BYTES
from app.widgets.table import clipboard_rows,check_size
from app.views.transfer import picture

MIME='application/x-orderflow-fragment-v1'


def external(mime,group):
    if not mime:raise DocumentError(tr('剪贴板中没有可粘贴的内容。'))
    if mime.hasFormat(MIME):
        try:
            raw=mime.data(MIME)
            if raw.size()>MAX_FILE_BYTES:raise ValueError()
            return validate_fragment(json.loads(bytes(raw)))
        except (ValueError,TypeError,KeyError,RecursionError,AttributeError,OverflowError) as exc:
            raise DocumentError(tr('剪贴板中的卡片格式无效或过大。')) from exc
    part={g:[] for g in GROUPS}
    dest=NOTES if group==NOTES else TEXT
    x=dict(id=uid(),expanded=True,name=tr('新建便签' if dest==NOTES else '新建文本'))
    if mime.hasImage() and dest==TEXT:
        image=mime.imageData()
        if image.isNull() or image.width()*image.height()>24000000:raise DocumentError(tr('图片无法解码'))
        buf=QByteArray()
        stream=QBuffer(buf)
        stream.open(QIODevice.WriteOnly)
        if not image.save(stream,'PNG'):raise DocumentError(tr('图片无法解码'))
        stream.close()
        picture(bytes(buf),64)
        x.update(name=tr('图片'),content='data:image/png;base64,'+base64.b64encode(bytes(buf)).decode('ascii'),of_image=True)
    else:
        body=mime.text()
        if len(body)>10000000:raise DocumentError(tr('剪贴板中的卡片格式无效或过大。'))
        table=dest==TEXT and ('\t' in body or body.lstrip().startswith('|') or
                               (mime.hasHtml() and '<table' in mime.html().lower()))
        if table:
            rows=clipboard_rows(mime)
            if rows and (len(rows[0])>1 or len(rows)>1):
                width=max(map(len,rows))
                check_size(len(rows),width)
                normalized=[row+['']*(width-len(row)) for row in rows]
                x.update(name=tr('表格'),content=grid_text(normalized),of_table=True)
        if 'content' not in x:
            if not body:raise DocumentError(tr('剪贴板中没有可粘贴的内容。'))
            x['content']=body
    part[dest].append(x)
    return validate_fragment(part)


class CardClipboard(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.part=None
        self.source=None
        self.cutting=False
        self.cut_ids=set()
        self.writing=False
        self.system=QApplication.clipboard()
        self.system.dataChanged.connect(self.changed)

    def changed(self):
        if not self.writing and self.part is not None:self.clear()

    def clear(self):
        old=self.source
        self.source=self.part=None
        self.cutting=False
        self.cut_ids=set()
        if old is self.w.session:self.w.refresh_selection()
        elif old is not None:self.w.discard_view(old)

    def notice(self,text):
        self.w.statusBar().showMessage(tr(text),3500)

    def visible(self,group):
        w=self.w
        if group==ORDERS:return [x['id'] for x in outline(w.controller.data,True)]
        return [x['id'] for x in w.controller.data[group] if group==NOTES or x['order_id']==w.controller.selected]

    def choose(self,group,ident,modifiers=Qt.NoModifier):
        w=self.w
        s=w.session
        old=s.selected_card
        multi=s.marked if old[0]==group else set()
        if modifiers & Qt.ShiftModifier:
            order=self.visible(group)
            first=s.anchor if s.anchor in order else old[1] if old[1] in order else ident
            if first in order and ident in order:
                a,b=sorted((order.index(first),order.index(ident)))
                multi=set(order[a:b+1])
        elif modifiers & Qt.ControlModifier:
            multi=set(multi or ([old[1]] if old[0]==group and old[1] else []))
            multi.symmetric_difference_update({ident})
            s.anchor=ident
            if ident not in multi and multi:
                ident=next((x for x in self.visible(group) if x in multi),ident)
        else:
            multi=set()
            s.anchor=ident
        s.marked=multi
        s.selected_card=(group,ident)
        if group==ORDERS and ident:w.controller.select(ident)
        else:w.refresh_selection()

    def selected(self):
        group,ident=self.w.selected_card
        if not ident and group==ORDERS:ident=self.w.controller.selected
        if not ident:raise DocumentError(tr('请先选中卡片标题。'))
        marked=self.w.session.marked
        return group,(marked.copy() if ident in marked else {ident})

    def check_structure(self,session,part=None):
        net=self.w.network
        if not session.controller.active or not net.structuring(session):
            raise DocumentError(tr('结构调整需要房主或管理员权限，并等待当前修改同步完成。'))
        if part and net.bound(session):
            if any((g,x['id']) in net.locks for g in GROUPS for x in part[g]):
                raise DocumentError(tr('选区包含正在编辑的卡片，请先释放编辑锁。'))

    def allowed(self,session=None):
        session=session or self.w.session
        return not self.w.network.guest(session) or session.network_allow_export

    @staticmethod
    def placement(session,part):
        group=primary(part)
        ids={x['id'] for x in roots(part)}
        return [(x['id'],x.get('parent_id'),x.get('order_id')) for x in session.controller.data[group] if x['id'] in ids]

    def copy(self,mode='full'):
        w=self.w
        w.commit()
        group,ids=self.selected()
        net=w.network
        if not self.allowed() and mode!='cut':
            raise DocumentError(tr('房主未允许下载或导出副本。'))
        part=collect(w.controller.data,group,ids,mode)
        if mode=='cut':self.check_structure(w.session,part)
        formatted=mode in ('md','toml','plain','names')
        if formatted and w.store.secret:
            if QMessageBox.question(w,tr('复制为'),tr('将把所选内容以明文写入系统剪贴板，是否继续？'),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        internal=not formatted and (w.store.secret is not None or net.bound() or mode=='cut')
        mime=None
        if not internal:
            mime=QMimeData()
            if not formatted:
                raw=json.dumps(portable(part),ensure_ascii=False,separators=(',',':')).encode('utf-8')
                if len(raw)>MAX_FILE_BYTES:raise DocumentError(tr('剪贴板中的卡片格式无效或过大。'))
                mime.setData(MIME,raw)
            mime.setText(readable(part,mode,tr('便签')))
        self.clear()
        if mime is not None:
            self.writing=True
            try:self.system.setMimeData(mime)
            finally:self.writing=False
        if not formatted:
            self.part=part
            self.cutting=mode=='cut'
            self.source=w.session if internal else None
            if self.cutting:
                self.original_position=self.placement(w.session,part)
                self.cut_ids={(g,x['id']) for g in GROUPS for x in part[g]}
                w.refresh_selection()
        self.notice('已标记剪切，粘贴后移动。Esc 取消。' if self.cutting else
                    '已复制到应用内剪贴板。' if internal else '已复制到剪贴板。')
        return True

    def check_cut(self):
        s=self.source
        part=self.part
        self.check_structure(s,part)
        group=primary(part)
        originals={x['id'] for x in roots(part)}
        if s.closed or self.placement(s,part)!=self.original_position or collect(s.controller.data,group,originals)!=part:
            raise DocumentError(tr('剪切来源已改变，请重新剪切。'))
        if self.w.session is not s and (self.w.network.bound(s) or self.w.network.bound()):
            raise DocumentError(tr('跨联机项目请使用复制，原卡片已保留。'))

    def paste(self,child=False,target=None):
        w=self.w
        w.commit()
        self.check_structure(w.session)
        group,after=target or w.selected_card
        c=w.controller
        if after and not c.item(group,after):after=None
        if group==ORDERS and (child or target is None):after=after or c.selected
        part=self.part or external(self.system.mimeData(),group)
        if self.cutting:self.check_cut()
        if self.source and self.source is not w.session and not self.allowed(self.source):
            raise DocumentError(tr('房主未允许下载或导出副本。'))
        if self.source and self.source.store.secret and self.source is not w.session and not w.store.secret:
            if QMessageBox.question(w,tr('粘贴'),tr('目标项目未加密。确认将加密项目中的内容粘贴到此处？'),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            if self.part is not part or c is not w.controller:return False
            self.check_structure(w.session)
            if self.cutting:self.check_cut()
        same=self.cutting and self.source is w.session
        candidate=deepcopy(c.data)
        dest,first,parent=insert(candidate,part,group,after,c.selected,child,same)
        if candidate==c.data:return
        if w.network.bound():
            from app.network.room import document_text
            document_text(candidate)
        cross=self.cutting and not same
        if cross:
            src=self.source.controller
            remaining=deepcopy(src.data)
            remove(remaining,part)
            validate(remaining)
        def apply():
            c.data=candidate
            c.selected=parent
        c.transact('Move cards' if self.cutting else 'Paste cards',apply)
        if c.data is not candidate:return
        if cross:
            def finish():
                src.data=remaining
                if not src.item(ORDERS,src.selected):
                    src.selected=next((x['id'] for x in remaining[ORDERS]),None)
            src.transact('Move cards',finish)
            if src.data is not remaining:
                c.undo()
                raise DocumentError(tr('剪切来源已改变，请重新剪切。'))
            self.source.selected_card=(ORDERS,src.selected)
            self.source.marked.clear()
            token=uid()
            for controller in (src,c):
                entry=controller.history.entries[-1]
                entry['move_token']=token
                entry['move_source']=controller is src
        w.session.marked.clear()
        w.selected_card=(dest,first)
        w.session.anchor=first
        if self.cutting:self.clear()
        session=w.session
        def reveal():
            if session is not w.session or w.selected_card!=(dest,first):return
            pane=w.panes[dest]
            card=pane.ensure_order(first) if dest==ORDERS else pane.cards.get(first)
            if not card:return
            card.setFocus()
            if dest==ORDERS:pane.tree.scrollToItem(pane.nodes[first])
            else:pane.scroll.ensureVisible(0,card.y(),0,16)
        # Run after the pane has restored its previous scroll position.
        QTimer.singleShot(0,w,lambda:QTimer.singleShot(0,w,reveal))
        if cross:self.notice('已跨标签移动，请保存两个项目。撤销会同时还原两边。')
        return True

    def undo_pair(self,c,entry,redo):
        # Both history heads must match. Never undo an unrelated edit in another tab.
        token=entry['move_token']
        for s in self.w.sessions:
            other=s.controller
            if other is c:continue
            index=other.history.index-(not redo)
            if 0<=index<len(other.history.entries) and other.history.entries[index].get('move_token')==token:
                if self.w.network.bound(s):break
                other.undo(redo,paired=True)
                return True
            if any(e.get('move_token')==token for e in other.history.entries):
                self.notice('请先撤销另一个标签中后续的修改。')
                return False
        # When the partner has closed, only the non-destructive direction is safe.
        if entry['move_source']!=redo:return True
        self.notice('另一侧的移动记录不可用，已保留当前内容。')
        return False

    def delete_many(self,group,ids):
        w=self.w
        part=collect(w.controller.data,group,ids)
        self.check_structure(w.session,part)
        count=sum(map(len,part.values()))
        if QMessageBox.question(w,tr('确认删除'),tr('将删除 {v0} 张卡片（含子项），是否继续？',v0=count),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        c=w.controller
        if collect(c.data,group,ids)!=part:return
        self.check_structure(w.session,part)
        def apply():
            remove(c.data,part)
            if not c.item(ORDERS,c.selected):
                c.selected=next((x['id'] for x in c.data[ORDERS]),None)
        c.transact('Delete cards',apply)
        w.session.marked.clear()
        w.selected_card=(ORDERS,c.selected)

    def run(self,fn):
        try:return fn()
        except (ValueError,TypeError,KeyError,csv.Error) as exc:
            self.notice(str(exc))
            return False

    def key(self,event):
        w=self.w
        widget=QApplication.focusWidget()
        if event.key()==Qt.Key_Escape and (self.cutting or w.session.marked):
            if self.cutting:self.clear()
            w.session.marked.clear()
            w.refresh_selection()
            return True
        if isinstance(widget,(QPlainTextEdit,QLineEdit,QTableWidget)):return False
        if event.modifiers()==(Qt.ControlModifier|Qt.ShiftModifier) and event.key()==Qt.Key_V:
            self.run(lambda:self.paste(True))
        elif event.matches(QKeySequence.Copy):self.run(self.copy)
        elif event.matches(QKeySequence.Cut):self.run(lambda:self.copy('cut'))
        elif event.matches(QKeySequence.Paste):self.run(self.paste)
        elif event.matches(QKeySequence.SelectAll):
            group=w.selected_card[0]
            ids=self.visible(group)
            if ids:
                w.session.marked=set(ids)
                w.selected_card=(group,ids[0])
                w.refresh_selection()
        else:return False
        return True

    def add_menu(self,menu,group,ident):
        w=self.w
        def add(m,label,fn,key='',enabled=True):
            action=m.addAction(tr(label)+('\t'+key if key else ''))
            action.setEnabled(enabled)
            action.triggered.connect(lambda checked=False:self.run(fn))
        if ident:
            add(menu,'复制',self.copy,'Ctrl+C',self.allowed())
            add(menu,'剪切',lambda:self.copy('cut'),'Ctrl+X',w.network.structuring())
        add(menu,'粘贴为同级' if group==ORDERS and ident else '粘贴',
            lambda:self.paste(target=(group,ident)),'Ctrl+V',w.network.structuring())
        if group==ORDERS and ident:
            add(menu,'粘贴为子级',lambda:self.paste(True,(group,ident)),'Ctrl+Shift+V',w.network.structuring())
        if ident:
            sub=menu.addMenu(tr('复制为'))
            sub.setEnabled(self.allowed())
            options=[('Markdown','md'),('纯文本','plain'),('仅名称','names'),('TOML','toml')]
            if group==ORDERS:options.extend([('仅条例结构','outline'),('项目模板','template')])
            for name,mode in options:add(sub,name,lambda mode=mode:self.copy(mode))

    def blank_menu(self,group,point):
        menu=QMenu(self.w)
        self.add_menu(menu,group,None)
        menu.exec(point)
        menu.deleteLater()
