"""Each shared table is one content field, guarded by its card's existing lock."""
from shiboken6 import isValid
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLineEdit,
                               QDialogButtonBox,QLabel,QMessageBox)
from app.models.document import uid,clone,DocumentError
from app.network.room import document_text
from app.services.i18n import tr
from app.storage.structured import grid_rows,grid_text
from app.widgets.table import Grid

GROUP='text_blocks'


def with_table_lock(w,ident,action,origin=None):
    net=w.network
    session=w.session
    if not net.bound():
        return w.safe(action)
    key=(GROUP,ident)
    if not net.editing():
        net.notice('当前没有编辑权限或连接已中断。')
        return
    owner=net.locks.get(key)
    if owner and owner!=net.ident:
        net.notice(tr('此卡片正在由 {v0} 编辑。',v0=net.members.get(owner,{}).get('name','')))
        return
    if key in net.actions or key in net.table_edits or key in net.table_releases:
        net.notice('请等待当前修改同步完成。')
        return
    initial=session.controller.item(*key)
    if not initial:return
    expected=initial['content']
    def acquired():
        item=session.controller.item(*key)
        if (w.session is not session or not net.editing(session) or net.locks.get(key)!=net.ident
                or not item or item['content']!=expected or not item.get('of_table')
                or (origin is not None and (not isValid(origin) or not origin.isVisible()
                    or w.panes[GROUP].cards.get(ident) is not origin.card))):
            if net.session is session:net.release(*key)
            net.notice('表格状态已改变，请重新编辑。')
            return
        net.table_edits.add(key)
        if not w.safe(action):
            net.finish_table(session,ident)
    # Use the newest card instance only if its content still matches the request.
    net.request_lock(key,acquired)


def save_cells(w,session,ident,rows):
    c=session.controller
    item=c.item(GROUP,ident)
    net=w.network
    if w.session is not session or not item or not item.get('of_table'):
        raise DocumentError(tr('表格状态已改变，请重新编辑。'))
    value=grid_text(rows)
    if value==item['content']:return
    if net.bound(session):
        if not net.editing(session) or net.locks.get((GROUP,ident))!=net.ident:
            raise DocumentError(tr('请先取得此卡片的编辑权。'))
        candidate=clone(c.data)
        next(x for x in candidate[GROUP] if x['id']==ident)['content']=value
        document_text(candidate)
    c.history.barrier()
    c.update(GROUP,ident,'content',value)
    c.history.barrier()
    if item['content']!=value:
        raise DocumentError(tr('表格状态已改变，请重新编辑。'))
    if net.host and net.session is session:net.publish()


def edit_grid(w,ident=None):
    if not w.controller.selected:
        w.error(tr('请先选择条例'))
        return
    if ident is not None:
        return with_table_lock(w,ident,lambda:show_grid(w,ident))
    if not w.network.structuring():
        w.network.notice('结构调整需要房主或管理员权限，并等待当前修改同步完成。')
        return
    return show_grid(w,None)


def show_grid(w,ident):
    session=w.session
    net=w.network
    shared=net.bound()
    c=session.controller
    parent=c.selected
    old=c.item(GROUP,ident) if ident else None
    if ident and not old:return False
    initial=old['content'] if old else None
    rows=grid_rows(initial) if old else [[tr('名称'),tr('数值')],['',''],['','']]
    dlg=QDialog(w)
    dlg.setWindowTitle(tr('编辑表格'))
    dlg.resize(740,480)
    layout=QVBoxLayout(dlg)
    name=QLineEdit(old['name'] if old else tr('表格'))
    name.setReadOnly(bool(shared and ident))
    if name.isReadOnly():name.setToolTip(tr('联机时请在卡片标题上重命名。'))
    layout.addWidget(name)
    hint=QLabel(tr('第一行为表头。选中起始单元格，按 Ctrl+V 粘贴 Excel 数据。'))
    hint.setWordWrap(True)
    layout.addWidget(hint)
    grid=Grid(rows,True)
    layout.addWidget(grid)
    bar=QHBoxLayout()
    layout.addLayout(bar)
    for label,kind in [('添加行','row'),('添加列','column'),('删除行','drop_row'),('删除列','drop_column')]:
        b=QPushButton(tr(label))
        b.setAutoDefault(False)
        b.clicked.connect(lambda checked=False,k=kind:grid.mutate(k))
        bar.addWidget(b)
    buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.rejected.connect(dlg.reject)
    layout.addWidget(buttons)

    def allowed():
        if w.session is not session or session.closed:return False
        if shared and (net.session is not session or not net.editing(session)):return False
        if not ident:return net.structuring() and bool(c.item('orders',parent))
        current=c.item(GROUP,ident)
        return (bool(current) and current['content']==initial and
                (not shared or (GROUP,ident) in net.table_edits and net.locks.get((GROUP,ident))==net.ident))

    def submit():
        grid.finish_cell()
        if not allowed():
            raise DocumentError(tr('表格状态已改变，请重新编辑。'))
        values=grid.values()
        if not name.text().strip():
            raise DocumentError(tr('请检查表名与表格大小。'))
        if old and shared:
            save_cells(w,session,ident,values)
            card=w.panes[GROUP].cards.get(ident)
            if card and hasattr(card,'grid'):card.grid.set_rows(values)
        else:
            def apply():
                target=c.item(GROUP,ident) if ident else None
                if target is None:
                    target=dict(id=uid(),order_id=parent,expanded=True,of_table=True)
                    c.data[GROUP].append(target)
                target.update(name=name.text().strip(),content=grid_text(values))
                if shared:document_text(c.data)
            c.transact('Table',apply)
            if shared and net.host:net.publish()
        return True

    if not shared:
        buttons.accepted.connect(dlg.accept)
        try:
            while dlg.exec():
                if w.safe(submit):break
        finally:
            dlg.deleteLater()
        return False

    # A modal exec() from a lock reply could block subsequent socket messages.
    def refresh():
        if not allowed():
            buttons.button(QDialogButtonBox.Ok).setEnabled(False)
            hint.setText(tr('编辑权已失效。无法提交，请复制需要保留的内容后关闭。'))

    def finish(result):
        net.changed.disconnect(refresh)
        if ident:net.finish_table(session,ident)
        dlg.deleteLater()

    def accept():
        if w.safe(submit):dlg.accept()

    buttons.accepted.connect(accept)
    net.changed.connect(refresh)
    dlg.finished.connect(finish)
    if ident:hint.setText(tr('已锁定整张表格。确定后同步，取消则放弃本次修改。'))
    dlg.open()
    return True
