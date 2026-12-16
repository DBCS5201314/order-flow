import logging
from pathlib import Path
import sys
from PySide6.QtCore import QStandardPaths, QLocale
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox
from app.views.main_window import MainWindow
from app.services.i18n import tr


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName('Order Flow 3 Preview')
    app.setOrganizationName('OrderFlow')
    app.setApplicationVersion('3.0.0rc3')
    root = Path(getattr(sys,'_MEIPASS',Path(__file__).parent))
    app.setWindowIcon(QIcon(str(root/'assets/icons/order-flow.ico')))
    if '--network-smoke-test' in sys.argv:
        from app.services.network_smoke import run
        index=sys.argv.index('--network-smoke-test')
        return run(app,sys.argv[index+1] if len(sys.argv)>index+1 else 'network-smoke.json')
    if '--smoke-test' in sys.argv:
        from app.services.smoke import run
        index = sys.argv.index('--smoke-test')
        return run(app,sys.argv[index+1] if len(sys.argv)>index+1 else 'smoke.json')
    if '--create-desktop-shortcut' in sys.argv:
        from app.services.config import Config
        from app.services.desktop_shortcut import command_report
        index = sys.argv.index('--create-desktop-shortcut')
        return command_report(Config(),sys.argv[index+1] if len(sys.argv)>index+1 else None)
    logdir = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    try:
        logdir.mkdir(parents=True,exist_ok=True)
    except OSError as exc:
        QMessageBox.critical(None,'Order Flow',tr('无法创建本地配置目录：{v0}\n{v1}',v0=logdir, v1=exc))
        return 1
    from logging.handlers import RotatingFileHandler
    handler = RotatingFileHandler(logdir/'order-flow.log',maxBytes=1_000_000,backupCount=2,encoding='utf-8')
    logging.basicConfig(handlers=[handler],level=logging.WARNING)
    def exception_hook(kind,value,tb):
        # Avoid logging user content and exception repr (which may contain raw TOML).
        logging.error('Unhandled exception type: %s',kind.__name__)
        QMessageBox.critical(None,'Order Flow',tr('操作遇到异常，当前内存数据保留。请尝试另存为。'))
    sys.excepthook = exception_hook
    try:
        startup_path = sys.argv[1] if len(sys.argv)>1 and not sys.argv[1].startswith('-') else None
        window = MainWindow(startup_path=startup_path)
    except OSError as exc:
        QMessageBox.critical(None,'Order Flow',tr('无法读取或写入本地配置：{v0}',v0=exc))
        return 1
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
