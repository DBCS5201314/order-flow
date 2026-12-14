"""File operations run off the GUI thread; only queued signals touch widgets."""
from PySide6.QtCore import QObject, Signal, QRunnable, QThreadPool, QEventLoop, Qt
from PySide6.QtWidgets import QProgressDialog


class Result(QObject):
    finished = Signal(object,object)


class Job(QRunnable):
    def __init__(self,action):
        super().__init__()
        self.action = action
        self.signals = Result()

    def run(self):
        try:
            value = self.action()
        except Exception as exc:
            self.signals.finished.emit(None,exc)
        else:
            self.signals.finished.emit(value,None)


def run_job(parent,label,action):
    loop = QEventLoop()
    result = []
    progress = QProgressDialog(label,'',0,0,parent)
    progress.setWindowTitle('Order Flow')
    progress.setWindowModality(Qt.ApplicationModal)
    progress.setCancelButton(None)
    progress.setMinimumDuration(0)
    progress.setMinimumWidth(360)
    progress.setWindowFlag(Qt.WindowCloseButtonHint,False)
    job = Job(action)
    def finish(value,error):
        result.extend([value,error])
        loop.quit()
    job.signals.finished.connect(finish,Qt.QueuedConnection)
    progress.show()
    QThreadPool.globalInstance().start(job)
    loop.exec()
    progress.close()
    progress.deleteLater()
    if result[1] is not None:
        raise result[1]
    return result[0]
