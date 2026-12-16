"""User document suggestions must never depend on the working directory."""
from pathlib import Path
import re
import sys
from PySide6.QtCore import QStandardPaths


def application_directories():
    if getattr(sys,'frozen',False):
        roots = [Path(sys.executable).resolve().parent]
        if getattr(sys,'_MEIPASS',None):
            roots.append(Path(sys._MEIPASS).resolve())
        return roots
    return [Path(__file__).resolve().parents[2]]


def in_application_directory(path):
    target = Path(path).resolve()
    return any(target.is_relative_to(root) for root in application_directories())


def documents_location():
    # Windows resolves redirected/OneDrive Documents through Qt's known folders.
    value = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return Path(value) if value else Path.home()/'Documents'


def suggested_output(name, source=None):
    # Metadata and user titles are not trusted filesystem paths. Make a leaf
    # filename that also works on Windows, even when running from source on Linux.
    name = re.split(r'[/\\]',str(name))[-1]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',name).rstrip(' .')
    if not name or name in ('.','..'):
        name = 'Untitled.ofd'
    if name.split('.',1)[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:
        name = '_'+name
    return dialog_directory(source)/name


def dialog_directory(source=None):
    if source and not in_application_directory(source) and Path(source).resolve().parent.is_dir():
        folder = Path(source).resolve().parent
    else:
        folder = documents_location()/'Order Flow'
        if not folder.is_absolute() or in_application_directory(folder):
            folder = Path.home()/'Documents'/'Order Flow'
        if not folder.is_absolute() or in_application_directory(folder):
            raise OSError('无法确定软件目录之外的文档保存位置。')
        folder.mkdir(parents=True,exist_ok=True)
    return folder
