from app.services.file_locations import dialog_directory
"""Explicit file exchange. Embedded images only, never follow file paths or web links."""
import base64
from pathlib import Path
import re
import tomllib
import tomlkit
from PySide6.QtCore import Qt,QByteArray,QBuffer,QIODevice
from PySide6.QtGui import QImageReader,QPixmap,QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,
    QCheckBox,QComboBox,QDialogButtonBox,QFileDialog,QMessageBox,QToolButton)
from app.models.document import blank,clone,uid,validate,DocumentError
from app.storage.toml_store import MAX_FILE_BYTES,Store
from app.storage.structured import parse_md,grid_text
from app.services.file_locations import suggested_output
from app.views.local_tools import L,open_copy,copy_prompt

TYPES={'jpg':'jpeg','jpeg':'jpeg','png':'png','webp':'webp'}
IMG=re.compile(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)')
MAX_IMAGE=6*1024*1024


def picture(raw,max_side=1200):
    if len(raw)>MAX_IMAGE:raise DocumentError(L('每张图片最大 6 MiB','Maximum image size is 6 MiB'))
    buf=QBuffer()
    buf.setData(QByteArray(raw))
    buf.open(QIODevice.ReadOnly)
    reader=QImageReader(buf)
    fmt=TYPES.get(bytes(reader.format()).decode('ascii','ignore').lower())
    size=reader.size()
    if not fmt or size.isEmpty() or size.width()*size.height()>24000000:
        raise DocumentError(L('仅支持 2400 万像素以内的 PNG、JPEG、WebP','Use PNG, JPEG or WebP up to 24 megapixels'))
    reader.setAutoTransform(True)
    if max_side is not None and max(size.width(),size.height())>max_side:reader.setScaledSize(size.scaled(max_side,max_side,Qt.KeepAspectRatio))
    image=reader.read()
    if image.isNull():raise DocumentError(L('图片无法解码','Unable to decode image'))
    return image,fmt


def decode_picture(uri,max_side=1200):
    match=IMG.fullmatch(uri)
    if not match or len(uri)>9_000_000:raise DocumentError('Invalid image data')
    image,fmt=picture(base64.b64decode(match[2],validate=True),max_side)
    if fmt!=match[1]:raise DocumentError('Image type mismatch')
    return image


def add_picture(w,ident=None):
    if w.network.bound():raise DocumentError(L('请离线添加或替换图片。','Add or replace images offline.'))
    c=w.controller
    parent=c.selected
    if not parent:raise DocumentError(L('请先选择条例','Select an order first'))
    path,_=QFileDialog.getOpenFileName(w,L('选择图片','Choose image'),str(dialog_directory(w.store.path)),'PNG / JPEG / WebP (*.png *.jpg *.jpeg *.webp)')
    if not path:return
    with open(path,'rb') as f:raw=f.read(MAX_IMAGE+1)
    _,fmt=picture(raw,500)
    uri='data:image/'+fmt+';base64,'+base64.b64encode(raw).decode('ascii')
    def change():
        if ident:c.item('text_blocks',ident)['content']=uri
        else:c.data['text_blocks'].append(dict(id=uid(),order_id=parent,name=Path(path).stem,expanded=True,content=uri,of_image=True))
    c.transact('Image',change)


def image_card(card,item,layout,header):
    w=card.window_ref
    button=QToolButton()
    button.setStyleSheet('QToolButton {padding:0;border:0;background:transparent;}')
    try:
        pix=QPixmap.fromImage(decode_picture(item['content'],600))
        height=min(245,pix.height())
        def fit():
            button.setIconSize(pix.size().scaled(max(1,button.width()-4),height,Qt.KeepAspectRatio))
        button.setIcon(QIcon(pix))
        button.resizeEvent=lambda event:fit()
        button.setMinimumWidth(0)
        from PySide6.QtWidgets import QSizePolicy
        button.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        def preview():
            from app.views.image_preview import ImagePreview
            dlg=ImagePreview(w,item['name'],decode_picture(item['content'],None))
            try:dlg.exec()
            finally:dlg.deleteLater()
        button.clicked.connect(lambda:w.safe(preview))
        button.setToolTip(L('点击查看大图','Click to enlarge'))
    except (ValueError,DocumentError):
        height=48
        button.setText(L('图片无法显示','Image unavailable'))
    button.setFixedHeight(height)
    layout.addWidget(button)
    replace=QToolButton()
    replace.setText(L('替换图片','Replace image'))
    replace.clicked.connect(lambda:w.safe(lambda:add_picture(w,item['id'])))
    layout.addWidget(replace,0,Qt.AlignCenter)
    card.setFixedHeight(header+height+replace.sizeHint().height()+12)
    card.image_button=button


def parse_config(text,title):
    source=tomllib.loads(text)
    doc=blank()
    doc['metadata']['name']=title
    def order(name,parent=None):
        o=dict(id=uid(),name=name,expanded=True)
        if parent:o['parent_id']=parent
        doc['orders'].append(o)
        return o
    def literal(v):
        if isinstance(v,str) and IMG.fullmatch(v):return v
        return tomlkit.dumps({'v':v}).split('=',1)[1].strip()
    def visit(obj,parent=None):
        root=None
        for key,value in obj.items():
            if isinstance(value,dict):
                if not parent and key=='notes' and all(not isinstance(v,dict) for v in value.values()):
                    for k,v in value.items():
                        doc['notes'].append(dict(id=uid(),name=k,expanded=True,content=literal(v)))
                else:visit(value,order(key,parent)['id'])
                continue
            if not parent and not root:
                root=order('Global')
                root['of_root']=True
            b=dict(id=uid(),name=key,order_id=parent or root['id'],expanded=True)
            if isinstance(value,list) and value and all(isinstance(v,dict) for v in value):
                keys=list(value[0])
                if not keys or any(set(v)!=set(keys) for v in value) or any(isinstance(x,dict) for v in value for x in v.values()):
                    raise DocumentError(L('表数组需要相同的列及简单值','Table arrays require matching columns with simple values'))
                b.update(of_table=True,content=grid_text([keys]+[[literal(row[k]) for k in keys] for row in value]))
            else:b['content']=literal(value)
            doc['text_blocks'].append(b)
    visit(source)
    return validate(doc)


def exchange_import(text,fmt,title,images=True,notes=True,colors=True,strip_numbers=False):
    data=parse_md(text,strip_numbers=strip_numbers) if fmt=='md' else parse_config(text,title)
    if not notes:data['notes']=[]
    if not colors:
        for group in ('orders','text_blocks','notes'):
            for x in data[group]:x.pop('color',None)
    keep=[]
    for b in data['text_blocks']:
        value=b['content']
        if fmt=='md':
            m=re.fullmatch(r'!\[[^\n]*?\]\((data:image/[^\n]+)\)',value)
            if m:value=m[1]
        if value.startswith('data:image/') and ';base64,' in value:
            if not images:continue
            decode_picture(value,200)
            b.update(of_image=True,content=value)
        keep.append(b)
    data['text_blocks']=keep
    return validate(data)


def exchange_export(data,fmt,images=False,notes=True,colors=True):
    out=clone(data)
    if not notes:out['notes']=[]
    if not colors:
        for group in ('orders','text_blocks','notes'):
            for item in out[group]:item.pop('color',None)
    keep=[]
    for block in out['text_blocks']:
        if block.get('of_image') is True:
            if not images:continue
            if fmt=='md':block['content']='![image]('+block['content']+')'
        keep.append(block)
    out['text_blocks']=keep
    return out


class Transfer(QDialog):
    def __init__(self,w,export=False,fmt='md'):
        super().__init__(w)
        self.w=w
        self.setWindowTitle(L('导入与导出','Import and export'))
        self.setMinimumWidth(485)
        layout=QVBoxLayout(self)
        layout.setSpacing(14)
        form=QFormLayout()
        self.direction=QComboBox()
        self.direction.addItems([L('导入为新项目','Import into a new tab'),L('导出当前项目','Export current project')])
        self.direction.setCurrentIndex(int(export))
        form.addRow(L('操作','Action'),self.direction)
        self.format=QComboBox()
        self.format.addItems(['Markdown (.md)','TOML (.toml)'])
        self.format.setCurrentIndex(int(fmt=='toml'))
        form.addRow(L('格式','Format'),self.format)
        self.images=QComboBox()
        self.images.addItems([L('略过图片','Skip images'),L('内嵌 Base64','Embedded Base64')])
        self.images.setCurrentIndex(int(not export))
        form.addRow(L('图片','Images'),self.images)
        layout.addLayout(form)
        self.notes=QCheckBox(L('包含便签','Include notes'))
        self.colors=QCheckBox(L('保留颜色标记','Preserve color tags'))
        self.notes.setChecked(True)
        self.colors.setChecked(True)
        self.profile=QCheckBox(L('结构化 Markdown（便于再次导入）','Structured Markdown for reimport'))
        self.profile.setChecked(True)
        self.strip_numbers=QCheckBox(L('移除旧版条例和便签编号（1、1.1 等）','Remove legacy order and note numbers (1, 1.1, …)'))
        self.strip_numbers.setToolTip(L('条例和便签分别检查，仅移除从 1 开始且与层级完整匹配的编号。','Orders and notes are checked separately. Only complete sequences starting at 1 are removed.'))
        for x in [self.notes,self.colors,self.profile,self.strip_numbers]:layout.addWidget(x)
        self.hint=QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        self.prompt_button=buttons.addButton(L('复制 AI 提示词','Copy AI prompt'),QDialogButtonBox.ActionRole)
        self.prompt_button.setAutoDefault(False)
        self.prompt_button.clicked.connect(lambda:w.safe(lambda:copy_prompt(w)))
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(lambda:w.safe(self.run))
        layout.addWidget(buttons)
        self.direction.currentIndexChanged.connect(lambda index:self.images.setCurrentIndex(1-index))
        self.direction.currentIndexChanged.connect(self.refresh)
        self.format.currentIndexChanged.connect(self.refresh)
        self.profile.toggled.connect(self.refresh)
        self.refresh()

    def refresh(self):
        export=self.direction.currentIndex()
        md=not self.format.currentIndex()
        self.prompt_button.setVisible(md)
        self.strip_numbers.setVisible(bool(md and not export))
        self.profile.setVisible(bool(md and export))
        self.colors.setVisible(bool(md and (not export or self.profile.isChecked())))
        count=sum(bool(x.get('of_image')) for x in self.w.controller.data['text_blocks'])
        if export:
            self.hint.setText(L(f'当前项目含 {count} 张图片。导出文件为明文，不含历史。Base64 会增加体积，可能包含原图定位信息。',
                                f'{count} images. Exports are unencrypted and exclude history. Base64 adds size and may include photo location data.'))
        elif md:self.hint.setText(L('使用 AI 提示词中的标题和卡片格式。仅识别内嵌图片，不下载外部链接。','Use the AI prompt format. Only embedded images are imported. No external links are fetched.'))
        else:self.hint.setText(L('配置表转为条例，键值转为卡片。字符串保留 TOML 引号。同列的表数组转为表格。','Sections become orders, keys become cards. Strings keep TOML quotes. Uniform table arrays become grids.'))

    def run(self):
        fmt='toml' if self.format.currentIndex() else 'md'
        opts=dict(images=bool(self.images.currentIndex()),notes=self.notes.isChecked(),colors=self.colors.isChecked())
        if self.direction.currentIndex():
            ok=self.w.export_config(opts) if fmt=='toml' else self.w.export_markdown(self.profile.isChecked(),opts)
            if ok:self.accept()
        else:
            path,_=QFileDialog.getOpenFileName(self,self.windowTitle(),str(dialog_directory(self.w.store.path)),f'{fmt} (*.{fmt})')
            if not path:return
            f=Path(path)
            if f.stat().st_size>MAX_FILE_BYTES:raise DocumentError('File exceeds 64 MiB')
            data=exchange_import(f.read_text(encoding='utf-8-sig'),fmt,f.stem,strip_numbers=self.strip_numbers.isChecked(),**opts)
            self.accept()
            open_copy(self.w,data)


def clean_copy(w):
    if not w.network.can_export():raise DocumentError(L('无导出权限','Export disabled'))
    w.commit()
    path,_=QFileDialog.getSaveFileName(w,L('导出无历史副本','Export without history'),
        str(suggested_output('Copy.ofd',w.store.path)),'Order Flow (*.ofd)')
    if not path:return
    target=Path(path)
    if target.suffix.lower()!='.ofd':target=Path(path+'.ofd')
    if target.exists() or any(s.store.path and s.store.path.resolve()==target.resolve() for s in w.sessions):
        raise DocumentError(L('请使用新的文件名。','Choose a new filename.'))
    store=Store()
    store.secret=w.store.secret
    data=w.network.export_snapshot()
    w.perform_io(L('导出副本','Export copy'),lambda:store.save(data,target,save_as=True))
