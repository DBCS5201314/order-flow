from copy import deepcopy
import pytest
from PySide6.QtCore import Qt,QTimer,QSizeF,QPoint,QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication,QPlainTextEdit
from app.widgets.card import Card
from app.views.main_window import MainWindow
from app.services.config import Config


@pytest.fixture
def window(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    def clean(obj):
        for session in obj.sessions:session.controller.saved=deepcopy(session.controller.data)
    qtbot.addWidget(w,before_close_func=clean);w.show();qtbot.wait(40)
    yield w
    clean(w);w.close()


def test_layout_notifications_during_measurement_do_not_create_timer_loop(window,qtbot,monkeypatch):
    w=window;order=w.controller.add('orders');ident=w.controller.add('text_blocks',order)
    qtbot.wait(60);card=w.panes['text_blocks'].cards[ident];layout=card.editor.document().documentLayout()
    original=layout.blockBoundingRect;measurements=[];timeouts=[];ticks=[]
    def reentrant_notification(block):
        measurements.append(block.blockNumber())
        layout.documentSizeChanged.emit(QSizeF(123,456))
        return original(block)
    monkeypatch.setattr(layout,'blockBoundingRect',reentrant_notification)
    card.height_timer.timeout.connect(lambda:timeouts.append(1))
    beat=QTimer(w);beat.setInterval(5);beat.timeout.connect(lambda:ticks.append(1));beat.start()
    card.editor.setPlainText('one\ntwo\nthree');qtbot.wait(140)
    assert measurements and len(timeouts)<6 and len(ticks)>8
    assert not card.height_timer.isActive()
    before=len(measurements)
    for _ in range(50):layout.documentSizeChanged.emit(QSizeF(123,456))
    qtbot.wait(60)
    assert len(measurements)==before and not card.height_timer.isActive()
    assert card.editor.toPlainText()=='one\ntwo\nthree'
    beat.stop()


@pytest.mark.parametrize('language,width,height',[
    ('zh_CN',800,480),('zh_CN',1280,800),('en',800,480),('en',1280,800)])
def test_welcome_hint_and_save_safety_keep_event_loop_responsive(window,qtbot,monkeypatch,language,width,height):
    calls=[];original=Card.fit_editor_height
    def counted(card):
        card._test_fits=getattr(card,'_test_fits',0)+1;calls.append(card._test_fits)
        return original(card)
    monkeypatch.setattr(Card,'fit_editor_height',counted)
    w=window;w.switch_language(language,persist=False);w.resize(width,height);w.open_tutorial(language)
    content={x['id']:x['content'] for group in ['text_blocks','notes'] for x in w.controller.data[group]}
    welcome=w.controller.data['orders'][0]['id']
    saving=next(x['id'] for x in w.controller.data['orders'] if x['name'].startswith('07'))
    hint=next(x['id'] for x in w.controller.data['text_blocks'] if not x['expanded'])
    ticks=[];beat=QTimer(w);beat.setInterval(5);beat.timeout.connect(lambda:ticks.append(1));beat.start()
    for _ in range(3):
        w.controller.select(welcome);qtbot.wait(40)
        card=w.panes['text_blocks'].cards[hint]
        if w.controller.item('text_blocks',hint)['expanded']:
            qtbot.mouseClick(card.arrow,Qt.LeftButton);qtbot.wait(40)
        qtbot.mouseClick(w.panes['text_blocks'].cards[hint].arrow,Qt.LeftButton);qtbot.wait(80)
        assert w.panes['text_blocks'].cards[hint].editor is not None
        w.controller.select(saving);qtbot.wait(80)
        pane=w.panes['text_blocks'];bar=pane.scroll.verticalScrollBar()
        bar.setValue(bar.maximum());qtbot.wait(20);bar.setValue(0)
    qtbot.wait(100);beat.stop()
    assert len(ticks)>25 and calls and max(calls)<12
    assert all(not c.height_timer.isActive() for p in w.panes.values() for c in p.cards.values())
    assert all(not c.editor.verticalScrollBar().isVisible() and c.editor.verticalScrollBar().maximum()==0
               for p in w.panes.values() for c in p.cards.values() if c.editor)
    assert {x['id']:x['content'] for group in ['text_blocks','notes'] for x in w.controller.data[group]}==content
    assert all('editor_height' not in x for group in ['text_blocks','notes'] for x in w.controller.data[group])


def test_long_and_short_editors_settle_across_scrollbar_threshold(window,qtbot):
    w=window;order=w.controller.add('orders');ident=w.controller.add('text_blocks',order);qtbot.wait(60)
    card=w.panes['text_blocks'].cards[ident]
    for text in ['line\n'*300,'short','line\n'*20,'short again']:
        card.editor.setPlainText(text);qtbot.wait(100)
        qtbot.waitUntil(lambda:not card.height_timer.isActive(),timeout=2000)
        assert not card.height_timer.isActive()
        if text.startswith('short'):
            assert card.editor.height()<80 and not card.editor.verticalScrollBar().isVisible()
            assert card.editor.verticalScrollBar().maximum()==0
        else:
            assert card.editor.height()>320 and not card.editor.verticalScrollBar().isVisible()
            assert card.editor.verticalScrollBar().maximum()==0
        assert card.editor.toPlainText()==text


@pytest.mark.parametrize('residual_range',[0,3])
def test_long_unbroken_lines_wrap_and_horizontal_wheel_does_not_move_content(window,qtbot,residual_range):
    w=window;w.config.values['wrap']=False # Old programmatic preference cannot restore horizontal mode.
    order=w.controller.add('orders');ident=w.controller.add('text_blocks',order);qtbot.wait(60)
    card=w.panes['text_blocks'].cards[ident];raw='https://example.org/'+'abcdef'*1000
    card.editor.setPlainText(raw);qtbot.wait(100)
    editor=card.editor;assert editor.lineWrapMode()==QPlainTextEdit.WidgetWidth
    horizontal_bar=editor.horizontalScrollBar()
    assert not horizontal_bar.isVisible() and editor.horizontalScrollBarPolicy()==Qt.ScrollBarAlwaysOff
    # The internal range is platform-dependent: Windows reported 3px even
    # though the scrollbar was hidden. Verify wrapping and actual movement.
    block=editor.document().begin()
    editor.document().documentLayout().blockBoundingRect(block)
    assert block.layout().lineCount()>1
    if residual_range:horizontal_bar.setRange(0,max(residual_range,horizontal_bar.maximum()))
    first=editor.textCursor();first.setPosition(0);origin=editor.cursorRect(first).x()
    horizontal_bar.setValue(horizontal_bar.maximum())
    assert horizontal_bar.value()==0 and editor.cursorRect(first).x()==origin
    vertical=w.panes['text_blocks'].scroll.verticalScrollBar();vertical.setValue(0)
    assert editor.verticalScrollBar().maximum()==0
    position=QPointF(15,15);global_pos=QPointF(editor.viewport().mapToGlobal(QPoint(15,15)))
    horizontal=QWheelEvent(position,global_pos,QPoint(),QPoint(-120,0),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
    QApplication.sendEvent(editor.viewport(),horizontal);qtbot.wait(30)
    assert horizontal_bar.value()==0 and editor.cursorRect(first).x()==origin and vertical.value()==0
    normal=QWheelEvent(position,global_pos,QPoint(),QPoint(0,-120),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
    QApplication.sendEvent(editor.viewport(),normal);qtbot.wait(30)
    assert vertical.value()>0
    assert editor.toPlainText()==raw and w.controller.item('text_blocks',ident)['content']==raw


def test_manual_shrink_uses_stable_inner_vertical_scroll_and_auto_reset_removes_it(window,qtbot):
    w=window;order=w.controller.add('orders');ident=w.controller.add('text_blocks',order);qtbot.wait(60)
    card=w.panes['text_blocks'].cards[ident];card.editor.setPlainText('line\n'*60);qtbot.wait(100)
    assert card.editor.height()>320 and not card.editor.verticalScrollBar().isVisible()
    qtbot.mousePress(card.grip,Qt.LeftButton,pos=QPoint(5,5))
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent
    point=QPointF(card.grip.mapToGlobal(QPoint(5,5)))+QPointF(0,-1000)
    QApplication.sendEvent(card.grip,QMouseEvent(QEvent.MouseMove,QPointF(5,-995),point,Qt.NoButton,Qt.LeftButton,Qt.NoModifier))
    qtbot.mouseRelease(card.grip,Qt.LeftButton,pos=QPoint(5,5));qtbot.wait(100)
    assert card.editor.verticalScrollBar().isVisible() and card.editor.verticalScrollBar().maximum()>0
    height=card.editor.height();qtbot.wait(100)
    assert card.editor.height()==height and not card.height_timer.isActive()
    qtbot.mouseDClick(card.grip,Qt.LeftButton,pos=QPoint(5,5));qtbot.wait(100)
    assert card.editor.height()>320 and not card.editor.verticalScrollBar().isVisible()
    assert card.editor.verticalScrollBar().maximum()==0
