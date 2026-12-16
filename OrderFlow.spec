# Build on the target OS. Windows keeps both standalone forms.
from pathlib import Path
import sys
root = Path(SPECPATH)
a = Analysis([str(root / 'main.py')], pathex=[str(root)],
             binaries=[], datas=[(str(root/'LICENSE'), '.'), (str(root/'assets'), 'assets'),
                                  (str(root/'LICENSES'), 'LICENSES'),
                                  (str(root/'THIRD_PARTY_NOTICES.md'), '.')],
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
             excludes=['PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets',
                       'PySide6.QtQml','PySide6.QtQuick','tkinter'], noarchive=False)
pyz = PYZ(a.pure)
icon = str(root/'assets/icons/order-flow.ico')
if sys.platform=='win32':
    onefile = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='Order Flow',
                  debug=False,bootloader_ignore_signals=False,strip=False,upx=False,
                  console=False,disable_windowed_traceback=True,icon=icon)
# A separate executable name avoids build-tree collisions; COLLECT sets the final name.
folder_exe = EXE(pyz,a.scripts,[],exclude_binaries=True,name='Order Flow',
                 debug=False,bootloader_ignore_signals=False,strip=False,upx=False,
                 console=False,disable_windowed_traceback=True,icon=icon if sys.platform=='win32' else None)
collection = COLLECT(folder_exe,a.binaries,a.datas,strip=False,upx=False,name='Order Flow')

if sys.platform=='darwin':
    app = BUNDLE(collection, name='Order Flow.app',
                 icon=str(root/'design/icons/order-flow-master.png'),
                 bundle_identifier='org.orderflow.desktop',
                 version='3.0.0',
                 info_plist={'NSLocalNetworkUsageDescription':
                             'Order Flow uses your local network when you host or join a room.'})
