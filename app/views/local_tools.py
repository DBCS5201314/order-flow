from app.services.file_locations import dialog_directory
from datetime import datetime
from pathlib import Path
import sys
from PySide6.QtCore import Qt,QSize
from app.widgets.table import Grid
from app.views.table_edit import edit_grid
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,
    QDialogButtonBox,QApplication,QFileDialog,QLineEdit,
    QLabel,QListWidget,QMessageBox)
from app.services.i18n import tr
from app.storage.structured import parse_md, grid_text, grid_rows
from app.storage.toml_store import read, MAX_FILE_BYTES
from app.models.document import uid, clone, DocumentError


def open_copy(w,data):
    w.commit()
    if w.network.bound():w.session.keep_empty=True
    w.prepare_tab()
    w.store=Store()
    w.controller.load(data)
    w.controller.force_dirty=True
    w.document_label=data['metadata']['name']+'.ofd'
    w.selected_card=('orders',w.controller.selected)
    w.render(capture=False)
    w.update_info()


def import_md(w):
    path,_=QFileDialog.getOpenFileName(w,tr('导入 Markdown…'),str(dialog_directory(w.store.path)),'Markdown (*.md *.markdown)')
    if not path:return
    path=Path(path)
    if path.stat().st_size>MAX_FILE_BYTES:raise DocumentError('File exceeds 64 MiB')
    open_copy(w,parse_md(path.read_text(encoding='utf-8-sig')))


def copy_prompt(w):
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))
    prompt=(root/'assets'/L('order-flow','order-flow-en')/'SKILL.md').read_text(encoding='utf-8').split('---\n',2)[-1]
    QApplication.clipboard().setText(prompt)
    w.statusBar().showMessage(tr('已复制 AI 提示词'),3000)


def duplicate(w,ident=None):
    w.commit()
    if not w.network.structuring():return
    new=w.controller.duplicate(ident)
    if new:w.selected_card=('orders',new)


from app.services.i18n import language
from app.storage.toml_store import Store,legacy_file
from PySide6.QtWidgets import QInputDialog,QPlainTextEdit,QTabWidget,QListWidgetItem,QSplitter,QComboBox,QWidget


def L(zh,en):
    return en if language()=='en' else zh


def version_dir(w):
    return w.config.root/'versions'/w.controller.data['metadata']['document_id']


def commit_history(w,history):
    if w.network.guest() or not w.store.path or w.tutorial_document:
        raise DocumentError(tr('请先保存本地项目。'))
    s=w.store
    def write():
        # Updating the index must never commit the live editor implicitly.
        disk=Store()
        disk.secret=s.secret
        current=disk.open(s.path)
        if disk.signature!=s.signature:raise DocumentError(L('文件已在外部更改','File changed on disk'))
        disk.history=history
        disk.save(current,backup=w.safety.backup)
        return disk
    updated=w.perform_io(tr('版本历史'),write)
    s.history,s.syntax,s.signature=updated.history,updated.syntax,updated.signature
    if updated.legacy_copy:
        w.statusBar().showMessage(L('旧格式副本已保留：','Legacy copy saved: ')+str(updated.legacy_copy),12000)
    if w.controller.dirty and w.config.get('recovery'):
        w.safety.write_recovery(w.controller.data,s,w.session.recovery_key)
    else:w.clear_recovery()


def snapshot(w,label,name=''):
    w.commit()
    entry=dict(id=uid(),at=datetime.now().astimezone().isoformat(timespec='seconds'),
               name=name.strip() or datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
               note=label.strip(),data=clone(w.controller.data))
    commit_history(w,[entry,*w.store.history])
    return entry


def password_dialog(w):
    if w.network.bound() or w.tutorial_document:
        w.error(L('请在本地项目副本中操作。','Use a local project copy.'))
        return
    s=w.store
    if s.secret:
        from app.storage.container import derive
        old,ok=QInputDialog.getText(w,'Order Flow',L('当前密码','Current password'),QLineEdit.Password)
        if not ok:return
        if not old or derive(old,s.secret[0])!=s.secret:raise DocumentError(L('密码错误','Wrong password'))
    prompt=L('输入新密码（至少 8 位）。密码无法找回。已有明文备份及旧副本不会被加密。','New password (8+ characters). No password recovery. Existing plaintext backups and copies remain unchanged.')
    if s.secret:prompt+=L('\n留空可移除密码。','\nLeave blank to remove encryption.')
    new,ok=QInputDialog.getText(w,'Order Flow',prompt,QLineEdit.Password)
    if not ok:return
    if new:
        if len(new)<8:raise DocumentError(L('密码至少 8 位','Use at least 8 characters'))
        check,ok=QInputDialog.getText(w,'Order Flow',L('再次输入新密码','Repeat new password'),QLineEdit.Password)
        if not ok:return
        if new!=check:raise DocumentError(L('两次密码不一致','Passwords do not match'))
    elif not s.secret or QMessageBox.question(w,'Order Flow',L('解除加密并以明文保存？','Remove encryption and save in plaintext?'))!=QMessageBox.Yes:return
    original=s.secret
    s.set_password(new)
    if s.path and legacy_file(s.path):
        try:
            if QMessageBox.question(w,'Order Flow',L('这是旧格式项目。将另存为新的加密文件，原文件仍为明文。继续？','Save a new encrypted copy? The legacy original will remain unencrypted.'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes or not w.save(True):
                s.secret=original
                return
        except Exception:
            s.secret=original
            raise
    elif s.path:
        # Use a separate writer so a cancelled/failing save cannot change the live key.
        writer=Store()
        writer.path,writer.syntax,writer.signature=s.path,s.syntax,s.signature
        writer.history,writer.secret=s.history,s.secret
        s.secret=original
        w.commit()
        data=clone(w.controller.data)
        result=w.perform_io(tr('保存'),lambda:writer.save(data,backup=w.safety.backup if original else None))
        w.store=writer
        w.controller.data=result
        w.controller.saved=clone(result)
        w.clear_recovery()
        w.update_info()
    else:
        try:
            if not w.save():
                s.secret=original
                return
        except Exception:
            s.secret=original
            raise
    QMessageBox.information(w,'Order Flow',L('已加密保存','Saved with encryption') if new else L('已解除加密','Encryption removed'))


def compare(before,after):
    lines=[]
    for group in ('orders','text_blocks','notes'):
        def indexed(doc):
            pos={}
            result={}
            for x in doc[group]:
                owner=x.get('parent_id',x.get('order_id'))
                pos[owner]=pos.get(owner,0)+1
                result[x['id']]=(x,pos[owner])
            return result
        a,b=indexed(before),indexed(after)
        for key in dict.fromkeys([*a,*b]):
            if key not in a:lines.append('+  '+b[key][0]['name'])
            elif key not in b:lines.append('−  '+a[key][0]['name'])
            elif a[key]!=b[key]:
                x,i=a[key];y,j=b[key]
                changes=[]
                if x['name']!=y['name']:changes.append(x['name']+' → '+y['name'])
                if x.get('content')!=y.get('content'):changes.append(L('内容','Content'))
                if i!=j or any(x.get(k)!=y.get(k) for k in ('order_id','parent_id')):changes.append(L('位置','Position'))
                if x.get('color')!=y.get('color'):changes.append(L('颜色','Color'))
                lines.append('~  '+y['name']+'  ·  '+(' / '.join(changes) or L('属性','Properties')))
                if x.get('content')!=y.get('content') and not (x.get('of_image') or y.get('of_image')):
                    from difflib import unified_diff
                    old=x.get('content','')
                    new=y.get('content','')
                    if len(old)+len(new)<8000:
                        lines.extend(list(unified_diff(old.splitlines(),new.splitlines(),n=1,lineterm=''))[2:])
                    else:
                        lines.append(f'{len(old)} → {len(new)} '+L('字符','characters'))
    return '\n'.join(lines) or L('与当前项目一致','Matches the current project')


class Versions(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.setWindowTitle(tr('版本历史'))
        self.resize(880,540)
        root=QVBoxLayout(self)
        root.setContentsMargins(20,18,20,18)
        root.setSpacing(12)
        self.title=QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setStyleSheet('font-size:16pt;font-weight:bold')
        root.addWidget(self.title)
        self.stats=QLabel()
        root.addWidget(self.stats)
        def row():
            r=QHBoxLayout()
            root.addLayout(r)
            return r
        def button(r,title,call):
            btn=QPushButton(title)
            btn.clicked.connect(lambda:w.safe(call))
            btn.setAutoDefault(False)
            r.addWidget(btn)
            return btn
        bar=row()
        self.name=QLineEdit()
        self.name.setPlaceholderText(L('版本名称 · 默认使用时间','Name · defaults to timestamp'))
        self.name.setMaxLength(80)
        self.note=QLineEdit()
        self.note.setPlaceholderText(tr('版本说明（可选）'))
        self.note.setMaxLength(300)
        bar.addWidget(self.name,2)
        bar.addWidget(self.note,3)
        self.create=button(bar,tr('创建版本'),self.save_version)
        split=QSplitter(Qt.Horizontal)
        self.history=QListWidget()
        self.history.setSpacing(4)
        self.history.setWordWrap(True)
        self.history.setTextElideMode(Qt.ElideNone)
        self.history.setStyleSheet('QListWidget::item {padding:5px 9px;border-radius:6px;} QListWidget::item:selected {background:#2366A3;color:white;}')

        split.addWidget(self.history)
        self.tabs=QTabWidget()
        self.preview=QPlainTextEdit()
        self.diff=QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.tabs.addTab(self.preview,L('内容预览','Preview'))
        comparison=QWidget()
        panel=QVBoxLayout(comparison)
        self.compare_target=QComboBox()
        self.compare_target.currentIndexChanged.connect(lambda _:self.details(self.history.currentRow()))
        panel.addWidget(self.compare_target)
        self.diff.setReadOnly(True)
        panel.addWidget(self.diff)
        self.tabs.addTab(comparison,L('版本对比','Compare'))
        split.addWidget(self.tabs)
        split.setSizes([285,510])
        root.addWidget(split,1)
        hint=QLabel(L('快照包含未保存的编辑，随文件携带。恢复会新建副本。','Snapshots include unsaved edits and travel with this file. Restore opens a copy.'))
        hint.setWordWrap(True)
        root.addWidget(hint)
        bar=row()
        self.rename=button(bar,L('修改信息','Edit details'),self.edit)
        self.delete=button(bar,L('删除','Delete'),self.remove)
        self.clear=button(bar,L('清空历史','Clear history'),lambda:self.remove(True))
        self.legacy=button(bar,L('导入旧快照','Import local snapshots'),self.import_old)
        bar.addStretch()
        self.restore=button(bar,tr('恢复为新副本'),self.restore_version)
        self.history.currentRowChanged.connect(self.details)
        self.enabled=bool(w.store.path and not w.tutorial_document and not w.network.guest())
        for field in (self.name,self.note,self.create):field.setEnabled(self.enabled)
        self.refresh()

    def refresh(self):
        w=self.w
        self.entries=w.store.history if self.enabled else []
        self.title.setText(w.store.path.name if self.enabled else tr('请先保存本地项目。'))
        self.legacy.setVisible(self.enabled and any(version_dir(w).glob('*.ofd')))
        size=w.store.path.stat().st_size if self.enabled and w.store.path.exists() else 0
        self.stats.setText(f"{len(self.entries)} "+L('个版本','versions')+f"    ·    {size/1024:.1f} KiB    ·    "+
                           (L('已加密','Encrypted') if w.store.secret else L('未加密','Unencrypted')))
        self.history.clear()
        self.compare_target.blockSignals(True)
        self.compare_target.clear()
        self.compare_target.addItem(L('对比当前编辑内容','Compare with current draft'))
        for entry in self.entries:
            self.compare_target.addItem(entry['name']+' · '+entry['at'][:16].replace('T',' '))
        self.compare_target.blockSignals(False)
        for e in self.entries:
            it=QListWidgetItem(e['name']+'\n'+e['at'][:19].replace('T',' '))
            it.setSizeHint(QSize(180,64))
            it.setToolTip(e['name']+' · '+e['note'])
            self.history.addItem(it)
        self.history.setCurrentRow(0 if self.entries else -1)
        self.details(self.history.currentRow())

    def details(self,i):
        for b in (self.restore,self.rename,self.delete,self.clear):b.setEnabled(i>=0)
        if i<0:
            self.preview.setPlainText(L('保存项目后，创建第一个版本。','Save a project, then create a version.'))
            self.diff.clear()
            return
        e=self.entries[i]
        d=clone(e['data'])
        images=0
        for x in d['text_blocks']:
            if x.get('of_image'):
                images+=1
                x['content']=L('[图片]','[Image]')
        from app.storage.markdown_export import render_markdown
        tables=sum(x.get('of_table') is True for x in d['text_blocks'])
        counts=[(len(d['orders']),L('条例','Orders')),(len(d['text_blocks'])-tables-images,L('正文','Texts')),
                (tables,L('表格','Tables')),(images,L('图片','Images')),(len(d['notes']),tr('便签'))]
        summary='   ·   '.join(f'{t} {n}' for n,t in counts)
        self.preview.setPlainText(e['name']+'   '+e['at'][:19].replace('T',' ')+'\n'+e['note']+'\n'+summary+'\n\n'+render_markdown(d,notes_title=tr('便签')))
        target=self.compare_target.currentIndex()-1
        other=self.entries[target]['data'] if target>=0 else self.w.controller.data
        self.diff.setPlainText(compare(e['data'],other))

    def save_version(self):
        snapshot(self.w,self.note.text(),self.name.text())
        self.note.clear()
        self.name.clear()
        self.refresh()

    def edit(self):
        i=self.history.currentRow()
        entry=self.entries[i]
        name,ok=QInputDialog.getText(self,'Order Flow',L('版本名称','Version name'),text=entry['name'])
        if not ok or not name.strip():return
        note,ok=QInputDialog.getText(self,'Order Flow',tr('版本说明（可选）'),text=entry['note'])
        if not ok:return
        entries=self.entries.copy()
        entries[i]=dict(entry,name=name.strip(),note=note)
        commit_history(self.w,entries)
        self.refresh()
        self.history.setCurrentRow(i)

    def remove(self,all_items=False):
        prompt=L('删除全部历史？','Delete all versions?') if all_items else L('删除选中版本？','Delete selected version?')
        if QMessageBox.question(self,'Order Flow',prompt,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        entries=self.entries.copy()
        if all_items:entries.clear()
        else:entries.pop(self.history.currentRow())
        commit_history(self.w,entries)
        self.refresh()

    def import_old(self):
        import hashlib
        entries=self.entries.copy()
        for path in sorted(version_dir(self.w).glob('*.ofd')):
            key=str(__import__('uuid').UUID(bytes=hashlib.sha256(path.read_bytes()).digest()[:16]))
            if any(e['id']==key for e in entries):continue
            data=read(path)[0]
            entries.insert(0,dict(id=key,at=datetime.fromtimestamp(path.stat().st_mtime).isoformat(),
                             name=path.stem,note=data['metadata'].pop('version_label',''),data=data))
        commit_history(self.w,entries)
        self.refresh()

    def restore_version(self):
        idx=self.history.currentRow()
        if idx<0 or self.w.network.guest():return
        data=clone(self.entries[idx]['data'])
        data['metadata']['document_id']=uid()
        data['metadata']['name']+=' - '+tr('副本')
        secret=self.w.store.secret
        self.accept()
        open_copy(self.w,data)
        self.w.store.secret=secret
