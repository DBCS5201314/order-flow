"""Project picker controls shared by Open and Save. Exports use separate dialogs."""
from pathlib import Path
from PySide6.QtCore import QObject, QEvent, Qt, QFile, QDir
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QFileDialog, QAbstractItemView, QComboBox,
    QDialogButtonBox, QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QWidget)
from app.views.local_tools import L
from app.services.file_locations import documents_location
from app.services.tutorials import bundled_tutorial_language
from app.themes.palette import palette, contrast


def protected(window, path):
    target = path.resolve()
    return bundled_tutorial_language(target) or any(
        session.store.path and session.store.path.resolve() == target for session in window.sessions)


def trash_project(window, parent, path):
    label = L('移到回收站', 'Move to Trash')
    try:
        if (path.suffix.lower() != '.ofd' or path.is_symlink() or not path.is_file()
                or protected(window, path)):
            QMessageBox.warning(parent, label, L('仅可移除未打开的 .ofd 项目，内置教程和链接受保护。',
                                                 'Select a closed .ofd project. Tutorials and links are protected.'))
            return False
        if not QFile.supportsMoveToTrash():
            raise OSError
        before = path.stat()
        box = QMessageBox(parent)
        box.setWindowTitle(label)
        box.setTextFormat(Qt.PlainText)
        box.setText(L('将此项目和其中的所有版本移到回收站？',
                      'Move this project and all its versions to the trash?'))
        box.setInformativeText(str(path))
        confirm = box.addButton(label, QMessageBox.DestructiveRole)
        cancel = box.addButton(L('取消','Cancel'), QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() != confirm:
            return False
        after = path.stat()
        if (path.is_symlink() or protected(window, path)
                or (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)
                != (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)):
            raise OSError
        # Never fall back to QFile.remove or unlink on unsupported volumes.
        if not QFile(str(path)).moveToTrash():
            raise OSError
        return True
    except OSError:
        QMessageBox.warning(parent, label, L('无法移到回收站。请检查文件是否已更改、被占用或所在磁盘是否支持回收站。',
            'Could not move to trash. Check for changes, file locks and trash support on this drive.'))
        return False


class PickerControls(QObject):
    """Attach to just the modal Qt picker created by the static file API."""
    def __init__(self, window, saving):
        super().__init__()
        self.window = window
        self.saving = saving
        self.dialog = None
        self.views = []

    def eventFilter(self, obj, event):
        if (self.dialog is None and event.type() == QEvent.Show and
                isinstance(obj, QFileDialog) and obj.parentWidget() is self.window):
            self.attach(obj)
        elif event.type() in (QEvent.ShortcutOverride, QEvent.KeyPress) and obj in self.views:
            if event.key() == Qt.Key_Delete:
                # Claim the key before Qt's internal delete shortcut can run.
                event.accept()
                if event.type() == QEvent.KeyPress and not event.isAutoRepeat():
                    self.remove()
                return True
        return False

    def attach(self, dialog):
        self.dialog = dialog
        dialog.setObjectName('projectPicker')
        if self.saving:
            dialog.setDefaultSuffix('ofd')
        p = palette(self.window.config)
        dialog.setStyleSheet(f"""
            QFileDialog#projectPicker QAbstractItemView {{border:1px solid {p['border']}; border-radius:6px; padding:3px;}}
            QLabel#projectTitle {{font-weight:600; font-size:14pt;}}
            QPushButton#projectPrimary {{background:{p['button']};color:{contrast(p['button'])};padding:6px 16px;}}
            QPushButton#projectPrimary:disabled {{background:{p['border']};color:{p['heading']};}}
        """)
        header = QWidget(dialog)
        row = QHBoxLayout(header)
        row.setContentsMargins(10,8,10,8)
        title = QLabel(dialog.windowTitle(),header)
        title.setObjectName('projectTitle')
        row.addWidget(title)
        row.addStretch()
        places = QComboBox(header)
        places.setObjectName('projectPlaces')
        places.addItem(L('常用位置','Locations'))
        places.addItem(L('文档','Documents'),str(documents_location()))
        folders = {documents_location()/'Order Flow': 'Order Flow'}
        if self.window.store.path:
            folders[self.window.store.path.parent] = L('当前项目目录','Current project folder')
        for filename in self.window.config.get('recent'):
            folder = Path(filename).parent
            if folder.is_absolute():
                folders.setdefault(folder,folder.name or str(folder))
        for folder, name in folders.items():
            places.addItem(name,str(folder))
            places.setItemData(places.count()-1,str(folder),Qt.ToolTipRole)
        places.setMaximumWidth(210)
        def navigate(index):
            path = places.itemData(index)
            places.setCurrentIndex(0)
            if path and Path(path).is_dir():
                dialog.setDirectory(path)
                self.refresh()
            elif path:
                QMessageBox.warning(dialog,dialog.windowTitle(),L('目录不可用，请选择其他位置。','Folder unavailable. Choose another location.'))
        places.activated.connect(navigate)
        row.addWidget(places)
        self.trash = QPushButton(L('移到回收站','Move to Trash'),header)
        self.trash.setObjectName('projectTrash')
        self.trash.setAutoDefault(False)
        self.trash.clicked.connect(self.remove)
        row.addWidget(self.trash)
        layout = dialog.layout()
        layout.setMenuBar(header)
        self.editor = dialog.findChild(QLineEdit,'fileNameEdit')
        self.preview = QLineEdit(dialog)
        self.preview.setReadOnly(True)
        self.preview.setObjectName('projectPath')
        self.preview.setAccessibleName(L('完整路径','Full path'))
        layout.addWidget(QLabel(L('保存到','Save to') if self.saving else L('路径','Path')),layout.rowCount(),0)
        layout.addWidget(self.preview,layout.rowCount()-1,1,1,layout.columnCount()-1)
        buttons = dialog.findChild(QDialogButtonBox)
        primary = buttons.button(QDialogButtonBox.Save if self.saving else QDialogButtonBox.Open)
        if primary:
            primary.setObjectName('projectPrimary')
            primary.style().unpolish(primary)
            primary.style().polish(primary)
            primary.setMinimumWidth(max(100,primary.sizeHint().width()))
        # Use a dedicated context menu so Qt never offers permanent deletion.
        for name in ('listView','treeView'):
            view = dialog.findChild(QAbstractItemView,name)
            if not view:continue
            if name=='treeView':
                head=view.header()
                head.setStretchLastSection(False)
                head.setSectionResizeMode(0,QHeaderView.Stretch)
                view.setColumnWidth(1,100)
                view.setColumnHidden(2,True)
                view.setColumnWidth(3,185)
            self.views.append(view)
            view.customContextMenuRequested.disconnect()
            view.customContextMenuRequested.connect(lambda pos,v=view:self.menu(v,pos))
        if self.views:
            self.views[0].selectionModel().selectionChanged.connect(self.refresh)
        if self.editor:self.editor.textChanged.connect(self.refresh)
        dialog.directoryEntered.connect(self.refresh)
        dialog.currentChanged.connect(self.refresh)
        dialog.resize(min(850,dialog.screen().availableGeometry().width()-30),
                      min(550,dialog.screen().availableGeometry().height()-60))
        self.refresh()

    def selected(self):
        for view in self.views:
            if not view.isVisible():continue
            rows = view.selectionModel().selectedRows()
            if len(rows)==1 and rows[0].parent()==view.rootIndex():
                path = Path(view.model().filePath(rows[0]))
                if path.suffix.lower()=='.ofd' and not view.model().isDir(rows[0]):
                    return path

    def refresh(self,*args):
        self.trash.setEnabled(self.selected() is not None)
        if not self.dialog:return
        files = self.dialog.selectedFiles()
        path = files[0] if files else self.dialog.directory().absolutePath()
        self.preview.setText(QDir.toNativeSeparators(path))
        self.preview.end(False)
        self.preview.setToolTip(self.preview.text())

    def menu(self,view,pos):
        index = view.indexAt(pos)
        if index.isValid():view.setCurrentIndex(index)
        menu = QMenu(self.dialog)
        if index.isValid():
            rename = self.dialog.findChild(QAction,'qt_rename_action')
            if rename:
                path = self.selected()
                if path is None or not protected(self.window,path):
                    menu.addAction(rename)
            action = menu.addAction(self.trash.text(),self.remove)
            action.setEnabled(self.selected() is not None)
            menu.addSeparator()
        for key in ('qt_new_folder_action','qt_show_hidden_action'):
            action = self.dialog.findChild(QAction,key)
            if action:menu.addAction(action)
        menu.exec(view.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def remove(self):
        path = self.selected()
        if path and trash_project(self.window,self.dialog,path):
            for view in self.views:view.clearSelection()
            if self.editor:self.editor.clear()
            self.refresh()


def choose(window,title,start,saving=False):
    controls = PickerControls(window,saving)
    app = QApplication.instance()
    app.installEventFilter(controls)
    try:
        picker = QFileDialog.getSaveFileName if saving else QFileDialog.getOpenFileName
        return picker(window,title,str(start),'Order Flow (*.ofd)',options=QFileDialog.DontUseNativeDialog)[0]
    finally:
        app.removeEventFilter(controls)


def access_prompt(window, path, error, saving):
    box = QMessageBox(window)
    box.setWindowTitle(L('保存未完成','Save incomplete') if saving else L('无法打开项目','Cannot open project'))
    box.setTextFormat(Qt.PlainText)
    box.setText(L('修改仍在当前标签页，请在关闭前保存。','Your edits are still in this tab. Save before closing.')
                if saving else L('无法读取所选文件。','The selected file could not be read.'))
    tip = L('请检查文件占用、只读属性和目录权限。可换个文件名或目录另存。',
            'Check file locks, read-only status and folder permissions. Try a different name or folder.') if saving else L(
            '请检查文件是否被占用，以及是否有读取权限。','Check for file locks and read permission.')
    box.setInformativeText(str(path)+'\n\n'+tip)
    box.setDetailedText(str(error))
    retry = box.addButton(L('重试','Retry'),QMessageBox.AcceptRole)
    other = box.addButton(L('另存为…','Save As…') if saving else L('选择其他文件…','Choose another…'),QMessageBox.ActionRole)
    cancel = box.addButton(L('继续编辑','Keep editing') if saving else L('取消','Cancel'),QMessageBox.RejectRole)
    box.setEscapeButton(cancel)
    box.setDefaultButton(other)
    box.exec()
    return 'retry' if box.clickedButton()==retry else 'other' if box.clickedButton()==other else 'cancel'
