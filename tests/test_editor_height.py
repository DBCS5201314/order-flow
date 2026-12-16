from copy import deepcopy
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
import pytest
from app.services.config import Config
from app.views.main_window import MainWindow
from app.storage.toml_store import Store


@pytest.fixture
def window(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    def clean(obj):
        for s in obj.sessions:s.controller.saved=deepcopy(s.controller.data)
    qtbot.addWidget(w,before_close_func=clean);w.show();qtbot.wait(30)
    yield w
    clean(w);w.close()


def card_with_text(w,qtbot,text,group='text_blocks'):
    if group=='text_blocks':
        order=w.controller.add('orders');ident=w.controller.add(group,order)
    else:ident=w.controller.add(group)
    w.controller.update(group,ident,'content',text)
    qtbot.wait(50)
    return w.panes[group].cards[ident]


@pytest.mark.parametrize('group',['text_blocks','notes'])
def test_loaded_and_edited_height_match_without_extra_lines(window,qtbot,tmp_path,group):
    w=window;card=card_with_text(w,qtbot,'',group);ident=card.ident
    empty=card.editor.height();card.editor.setPlainText('one line');qtbot.wait(30)
    single=card.editor.height();line=card.editor.fontMetrics().lineSpacing()
    assert empty-single>=line-3 and single<line*2
    source=tmp_path/'height.ofd';Store().save(w.controller.data,source)
    selected=w.controller.selected;w.controller.load(Store().open(source))
    if selected:w.controller.select(selected)
    qtbot.wait(50);card=w.panes[group].cards[ident]
    assert abs(card.editor.height()-single)<=1
    card.editor.setPlainText('one line\n\n');qtbot.wait(30)
    assert card.editor.height()>=single+line*2-3
    assert w.controller.item(group,ident)['content']=='one line\n\n'
    assert 'editor_height' not in w.controller.item(group,ident)


def test_auto_wrap_resize_long_text_and_manual_height(window,qtbot):
    w=window;card=card_with_text(w,qtbot,'words '*60)
    w.splitter.setSizes([250,700,250]);qtbot.wait(40);wide=card.editor.height()
    w.splitter.setSizes([450,300,450]);qtbot.wait(50);narrow=card.editor.height()
    assert narrow>wide
    card.editor.setPlainText('x\n'*300);qtbot.wait(30)
    assert card.editor.height()>320 and card.editor.verticalScrollBar().maximum()==0
    w.controller.update('text_blocks',card.ident,'editor_height',175);qtbot.wait(40)
    w.controller.expand('text_blocks',card.ident,False);qtbot.wait(30)
    w.controller.expand('text_blocks',card.ident,True);qtbot.wait(30)
    card=w.panes['text_blocks'].cards[card.ident]
    assert card.editor.height()==175
    card.editor.setPlainText('short');qtbot.wait(30)
    w.resize(900,600);qtbot.wait(30)
    assert card.editor.height()==175


def test_drag_height_remains_manual_after_content_and_reload(window,qtbot,tmp_path):
    w=window;card=card_with_text(w,qtbot,'short')
    before=card.editor.height()
    qtbot.mousePress(card.grip,Qt.LeftButton,pos=QPoint(5,5))
    local=QPointF(5,125);global_pos=QPointF(card.grip.mapToGlobal(local.toPoint()))
    event=QMouseEvent(QEvent.MouseMove,local,global_pos,Qt.NoButton,Qt.LeftButton,Qt.NoModifier)
    QApplication.sendEvent(card.grip,event);qtbot.wait(25)
    manual=card.editor.height()
    assert manual>before+50
    qtbot.mouseRelease(card.grip,Qt.LeftButton,pos=QPoint(5,5));qtbot.wait(25)
    assert w.controller.item('text_blocks',card.ident)['editor_height']==manual
    card.editor.setPlainText('short\nsecond line');qtbot.wait(25)
    assert card.editor.height()==manual
    source=tmp_path/'manual.ofd';Store().save(w.controller.data,source)
    selected=w.controller.selected;ident=card.ident
    w.controller.load(Store().open(source));w.controller.select(selected);qtbot.wait(40)
    assert w.panes['text_blocks'].cards[ident].editor.height()==manual


def move_grip(card,global_origin,delta):
    global_pos=global_origin+QPointF(0,delta)
    local=QPointF(card.grip.mapFromGlobal(global_pos.toPoint()))
    QApplication.sendEvent(card.grip,QMouseEvent(QEvent.MouseMove,local,global_pos,Qt.NoButton,Qt.LeftButton,Qt.NoModifier))


@pytest.mark.parametrize('group',['text_blocks','notes'])
def test_repeated_expand_then_shrink_below_old_floor_and_reload(window,qtbot,tmp_path,group):
    w=window;card=card_with_text(w,qtbot,'short',group)
    for delta in [220,-120,-300,400,-500]:
        qtbot.mousePress(card.grip,Qt.LeftButton,pos=QPoint(5,5))
        origin=QPointF(card.grip.mapToGlobal(QPoint(5,5)))
        move_grip(card,origin,delta);qtbot.wait(25)
        qtbot.mouseRelease(card.grip,Qt.LeftButton,pos=QPoint(5,5));qtbot.wait(25)
        assert card.grip.start is None
    compact=card.editor.height()
    assert 24<=compact<80 and card.height()<150
    assert card.controller.item(group,card.ident)['editor_height']==compact
    path=tmp_path/'compact.ofd';Store().save(w.controller.data,path)
    selected=w.controller.selected;ident=card.ident
    w.controller.load(Store().open(path))
    if selected:w.controller.select(selected)
    qtbot.wait(50)
    assert w.panes[group].cards[ident].editor.height()==compact


def test_drag_can_reverse_direction_before_releasing(window,qtbot):
    card=card_with_text(window,qtbot,'short')
    qtbot.mousePress(card.grip,Qt.LeftButton,pos=QPoint(5,5))
    origin=QPointF(card.grip.mapToGlobal(QPoint(5,5)))
    move_grip(card,origin,250);qtbot.wait(25);expanded=card.editor.height()
    move_grip(card,origin,30);qtbot.wait(25)
    assert card.editor.height()<expanded-150
    qtbot.mouseRelease(card.grip,Qt.LeftButton,pos=QPoint(5,5))


def test_double_click_removes_old_fixed_height_and_undo_redo_work(window,qtbot):
    w=window;card=card_with_text(w,qtbot,'short');ident=card.ident
    w.controller.update('text_blocks',ident,'editor_height',240)
    w.controller.expand('text_blocks',ident,False);qtbot.wait(25)
    w.controller.expand('text_blocks',ident,True);qtbot.wait(25)
    card=w.panes['text_blocks'].cards[ident];assert card.editor.height()==240
    qtbot.mouseDClick(card.grip,Qt.LeftButton,pos=QPoint(5,5))
    assert 'editor_height' not in w.controller.item('text_blocks',ident)
    assert card.editor.height()<80
    # Undo and redo rebuild the pane on the next event-loop turn.
    cards=lambda:w.panes['text_blocks'].cards
    w.controller.undo()
    assert w.controller.item('text_blocks',ident)['editor_height']==240
    qtbot.waitUntil(lambda:cards()[ident].editor.height()==240,timeout=2000)
    w.controller.undo(True)
    assert 'editor_height' not in w.controller.item('text_blocks',ident)
    qtbot.waitUntil(lambda:cards()[ident].editor.height()<80 and
                    cards()[ident]._height_signature==cards()[ident].height_signature(),timeout=2000)


def test_clicking_grip_does_not_disable_auto_height(window,qtbot):
    card=card_with_text(window,qtbot,'short')
    qtbot.mouseClick(card.grip,Qt.LeftButton,pos=QPoint(5,5));qtbot.wait(20)
    qtbot.mouseClick(card.grip,Qt.RightButton,pos=QPoint(5,5));qtbot.wait(20)
    assert card.grip.start is None
    assert 'editor_height' not in card.controller.item(card.group,card.ident)


def test_lost_mouse_capture_cancels_drag_and_restores_auto(window,qtbot):
    card=card_with_text(window,qtbot,'short')
    # Wait for this document and viewport to finish fitting. Font metrics
    # alone do not include the editor margins or the platform minimum size.
    qtbot.waitUntil(lambda:not card.height_timer.isActive() and
                    card._height_signature==card.height_signature(),timeout=2000)
    before=card.editor.height()
    qtbot.mousePress(card.grip,Qt.LeftButton,pos=QPoint(5,5))
    move_grip(card,QPointF(card.grip.mapToGlobal(QPoint(5,5))),200);qtbot.wait(20)
    assert card.editor.height()>before
    card.grip.releaseMouse()
    # Offscreen has no native capture-loss notification. Deliver the platform
    # event explicitly, as with the synthetic mouse moves above.
    QApplication.sendEvent(card.grip,QEvent(QEvent.UngrabMouse));qtbot.wait(25)
    assert card.grip.start is None and card.editor.height()==before
    assert 'editor_height' not in card.controller.item(card.group,card.ident)


@pytest.mark.parametrize('group',['text_blocks','notes'])
def test_reset_height_is_immediate_even_with_pending_layout(window,qtbot,group):
    card=card_with_text(window,qtbot,'short',group)
    ident=card.ident
    c=window.controller
    c.update(group,ident,'editor_height',240)
    c.expand(group,ident,False)
    c.expand(group,ident,True)
    card=window.panes[group].cards[ident]
    assert card.editor.height()==240
    # A busy event loop may postpone a pending resize. The explicit reset
    # must fit the editor and its enclosing card before returning.
    card.height_timer.start(60000)
    qtbot.mouseDClick(card.grip,Qt.LeftButton,pos=QPoint(5,5))
    assert 'editor_height' not in c.item(group,ident)
    assert card.editor.height()<80
    assert card.height()<240
    assert card.editor.verticalScrollBarPolicy()==Qt.ScrollBarAlwaysOff
    card.height_timer.setInterval(16)
    card.editor.setPlainText("line\n"*8)
    qtbot.waitUntil(lambda:card.editor.height()>100,timeout=2000)
