"""Measure warm tab switches and branch toggles. Does not touch user files."""
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app.models.document import blank, uid
from app.services.config import Config
from app.views.main_window import MainWindow


def project(count):
    data = blank()
    for i in range(count):
        order = dict(id=uid(), name=f'chapter {i}', expanded=True)
        if i % 5:
            order['parent_id'] = data['orders'][i-i%5]['id']
        data['orders'].append(order)
        for j in range(8 if i == 0 else 2):
            data['text_blocks'].append(dict(id=uid(), name=f'text {j}', expanded=True,
                                            content='short body '*24, order_id=order['id']))
    return data


def measure(app, action):
    for _ in range(2):
        action()
        QTest.qWait(35)
    samples = []
    for _ in range(10):
        start = perf_counter()
        action()
        for _ in range(3):
            app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        samples.append((perf_counter()-start)*1000)
        QTest.qWait(30)
    return round(median(samples), 2)


def main():
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        for n in (20, 120):
            w = MainWindow(Config(Path(tmp)/str(n)), False)
            w.show()
            w.resize(1000, 700)
            for _ in range(2):
                w.prepare_tab()
                w.controller.load(project(n))
                QTest.qWait(60)

            def switch():
                w.tabs.setCurrentIndex(1-w.tabs.currentIndex())

            def toggle():
                w.panes['orders'].cards[w.controller.selected].arrow.click()

            print(n, 'orders, median ms: switch', measure(app, switch),
                  'toggle', measure(app, toggle), flush=True)
            for session in w.sessions:
                session.controller.saved = session.controller.data
            w.exit_app()


if __name__ == '__main__':
    main()
