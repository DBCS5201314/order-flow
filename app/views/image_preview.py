"""Full-resolution viewing without creating a new bitmap at each zoom level."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (QDialog, QGraphicsView, QGraphicsScene, QHBoxLayout,
                               QLabel, QToolButton, QVBoxLayout)
from app.views.local_tools import L


class ImageView(QGraphicsView):
    scale_changed = Signal(float)

    def __init__(self, image):
        super().__init__()
        self.fitting = True
        self.setScene(QGraphicsScene(self))
        self.minimum_ratio = .01
        self.photo = self.scene().addPixmap(QPixmap.fromImage(image))
        self.photo.setTransformationMode(Qt.SmoothTransformation)
        self.setSceneRect(self.photo.boundingRect())
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setFocusPolicy(Qt.StrongFocus)

    def ratio(self):
        return self.transform().m11() * self.viewport().devicePixelRatioF()

    def fit(self):
        self.fitting = True
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
        # Fit can be smaller than 1% for panoramas, and larger than 100%
        # for small illustrations. Keep the wheel usable at both extremes.
        if self.ratio() > 32:
            self.setTransform(QTransform.fromScale(32/self.devicePixelRatioF(), 32/self.devicePixelRatioF()))
        self.minimum_ratio = min(.01, self.ratio()/4)
        self.scale_changed.emit(self.ratio())

    def zoom(self, ratio, cursor=False):
        self.fitting = False
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse if cursor
                                     else QGraphicsView.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scale = min(32., max(self.minimum_ratio, ratio)) / self.viewport().devicePixelRatioF()
        self.setTransform(QTransform.fromScale(scale, scale))
        self.scale_changed.emit(self.ratio())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, 'fitting', False) and self.scene():
            self.fit()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            self.zoom(self.ratio() * 1.25**max(-5, min(5, delta/120)), True)
            event.accept()
        else:
            super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.fitting:
                self.zoom(1, True)
            else:
                self.fit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class ImagePreview(QDialog):
    def __init__(self, parent, title, image):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.resize(self.screen().availableGeometry().size() * .86)
        box = QVBoxLayout(self)
        self.view = ImageView(image)
        bar = QHBoxLayout()
        box.addLayout(bar)
        box.addWidget(self.view, 1)

        def button(label, action):
            control = QToolButton()
            control.setText(label)
            control.clicked.connect(lambda checked=False: action())
            bar.addWidget(control)
            return control

        button(L('适应窗口','Fit'), self.view.fit)
        button('−', lambda: self.view.zoom(self.view.ratio()/1.25))
        self.percent = QLabel()
        self.percent.setAlignment(Qt.AlignCenter)
        bar.addWidget(self.percent)
        self.view.scale_changed.connect(lambda value: self.percent.setText(f'{value*100:.1f}%'))
        button('+', lambda: self.view.zoom(self.view.ratio()*1.25))
        button('100%', lambda: self.view.zoom(1))
        bar.addStretch()
        self.full = button(L('全屏','Full screen'), self.toggle_full)
        button(L('关闭','Close'), self.reject)
        self.view.setToolTip(L('滚轮缩放，拖动平移，双击切换原图与适应窗口，F11 全屏',
                               'Wheel to zoom, drag to pan, double-click for 100% or fit, F11 for full screen'))
        self.view.setFocus()
        self.view.fit()

    def toggle_full(self):
        if self.isFullScreen():
            self.showMaximized() if self.was_maximized else self.showNormal()
            self.full.setText(L('全屏','Full screen'))
        else:
            self.was_maximized = self.isMaximized()
            self.showFullScreen()
            self.full.setText(L('退出全屏','Exit full screen'))

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_F11 or (key == Qt.Key_Escape and self.isFullScreen()):
            self.toggle_full()
        elif key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self.view.zoom(self.view.ratio() * (.8 if key == Qt.Key_Minus else 1.25))
        elif key == Qt.Key_0:
            self.view.fit()
        elif key == Qt.Key_1:
            self.view.zoom(1)
        else:
            super().keyPressEvent(event)
