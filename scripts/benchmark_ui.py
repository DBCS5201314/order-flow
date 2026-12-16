"""Optional synthetic desktop benchmark. Run from source with the project interpreter."""
import os
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication,QTableWidgetSelectionRange
from PySide6.QtTest import QTest
from app.views.main_window import MainWindow
from app.services.config import Config
from app.models.document import blank,uid,validate
from app.storage.structured import grid_text


def project(n):
    doc=blank()
    for i in range(n):
        order=dict(id=uid(),name='chapter '+str(i),expanded=True)
        if i%5:
            order['parent_id']=doc['orders'][i-i%5]['id']
        doc['orders'].append(order)
        for j in range(8 if i==0 else 2):
            doc['text_blocks'].append(dict(id=uid(),name='text '+str(j),expanded=True,
                content='short body '*24,order_id=order['id']))
    return doc


def large_project():
    doc=project(1000)
    for i in range(1,20):
        doc['orders'][i]['parent_id']=doc['orders'][i-1]['id']
    for i in range(5000-len(doc['text_blocks'])):
        doc['text_blocks'].append(dict(id=uid(),name='body',expanded=True,content='text',
            order_id=doc['orders'][1+i%999]['id']))
    for i in range(100):
        doc['notes'].append(dict(id=uid(),name='note',expanded=True,content='hello'))
    doc['text_blocks'][0]['content']='word '*20000
    return validate(doc)


def elapsed(action):
    start=perf_counter()
    action()
    for _ in range(3):
        QApplication.processEvents()
    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    return (perf_counter()-start)*1000


def measure(action):
    for _ in range(2):
        elapsed(action)
        QTest.qWait(35)
    times=[]
    for _ in range(10):
        times.append(elapsed(action))
        QTest.qWait(30)
    return round(median(times),2)


def run(tmp):
    w=MainWindow(Config(tmp),False)
    w.show()
    w.resize(1000,700)
    for _ in range(2):
        w.prepare_tab()
        w.controller.load(project(120))
        QTest.qWait(80)

    def toggle():
        w.panes['orders'].cards[w.controller.selected].arrow.click()

    print('switch_ms',measure(lambda:w.tabs.setCurrentIndex(1-w.tabs.currentIndex())))
    print('toggle_120_ms',measure(toggle))
    w.new()
    doc=project(1)
    doc['text_blocks']=doc['text_blocks'][:1]
    item=doc['text_blocks'][0]
    item.update(of_table=True,content=grid_text([[str(i+j) for j in range(20)] for i in range(1001)]))
    w.controller.load(doc)
    QTest.qWait(100)
    grid=w.panes['text_blocks'].cards[item['id']].grid
    grid.setRangeSelected(QTableWidgetSelectionRange(1,0,2,1),True)

    def edit():
        grid.begin_cell(1,0,'1' if grid.item(1,0).text()=='2' else '2')
        grid.finish_cell()

    print('copy_2x2_ms',measure(grid.copy))
    print('edit_cell_ms',measure(edit))
    doc=large_project()
    w.new()
    print('load_model_and_render_ms',round(elapsed(lambda:w.controller.load(doc)),2))
    QTest.qWait(150)
    print('toggle_large_ms',measure(toggle))
    print('update_info_ms',measure(w.update_info))
    if sys.platform.startswith('linux'):
        import resource
        print('peak_rss_mib',round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1))
    w.hide()


if __name__=='__main__':
    if os.environ['QT_QPA_PLATFORM']!='offscreen':
        sys.exit('Use QT_QPA_PLATFORM=offscreen to keep clipboard tests isolated.')
    app=QApplication([])
    with TemporaryDirectory() as folder:
        run(Path(folder))
