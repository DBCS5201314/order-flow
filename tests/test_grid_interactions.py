from PySide6.QtCore import Qt,QMimeData
from PySide6.QtWidgets import QApplication,QTableWidgetSelectionRange
from app.widgets.table import Grid,clipboard_rows
from app.storage.structured import grid_rows,parse_md
from app.views.main_window import MainWindow
from app.services.config import Config


def test_grid_copy_paste_unicode_undo_and_markdown(qtbot):
    rows=[['H1','H2'],['a\tb','line\nbreak'],['甲|乙','"quoted"']]
    g=Grid(rows,True)
    qtbot.addWidget(g)
    g.show()
    g.selectAll()
    qtbot.keyClick(g,Qt.Key_C,Qt.ControlModifier)
    assert clipboard_rows(QApplication.clipboard().mimeData())==rows
    g.copy(True)
    assert grid_rows(QApplication.clipboard().text())==rows
    g.setCurrentCell(1,0)
    qtbot.keyClick(g,Qt.Key_V,Qt.ControlModifier)
    assert g.values()==[rows[0]]+rows
    qtbot.keyClick(g,Qt.Key_Z,Qt.ControlModifier)
    assert g.values()==rows
    qtbot.keyClick(g,Qt.Key_Y,Qt.ControlModifier)
    assert g.values()==[rows[0]]+rows
    g.clearSelection()
    g.setRangeSelected(QTableWidgetSelectionRange(1,0,2,1),True)
    qtbot.keyClick(g,Qt.Key_X,Qt.ControlModifier)
    assert g.values()[1:3]==[['',''],['','']]
    assert clipboard_rows(QApplication.clipboard().mimeData())==rows[:2]


def test_html_table_as_text_only(qapp):
    mime=QMimeData()
    mime.setHtml('<table><tr><th>A</th><th>B</th></tr><tr><td>中&amp;文</td><td>1<br>2</td></tr></table>')
    assert clipboard_rows(mime)==[['A','B'],['中&文','1\n2']]


def test_grid_inline_double_click_escape_and_delete(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path),False)
    def cleanup(obj):
        obj.controller.saved=obj.controller.data
        obj.config.values['close_to_tray']=False
    qtbot.addWidget(w,before_close_func=cleanup)
    w.show()
    w.activateWindow()
    w.controller.load(parse_md('# Demo\n## A\n**Grid**\n| A | B |\n| --- | --- |\n| 1 | 2 |'))
    w.render()
    block=w.controller.data['text_blocks'][0]
    grid=w.panes['text_blocks'].cards[block['id']].grid
    qtbot.waitUntil(grid.isVisible)
    pos=grid.visualItemRect(grid.item(1,0)).center()
    qtbot.mouseClick(grid.viewport(),Qt.LeftButton,pos=pos)
    qtbot.mouseDClick(grid.viewport(),Qt.LeftButton,pos=pos)
    assert grid.cell_editor
    edit=grid.cell_editor[0]
    edit.setPlainText('discard')
    qtbot.keyClick(edit,Qt.Key_Escape)
    assert not grid.cell_editor and grid.item(1,0).text()=='1'
    qtbot.keyClick(grid,Qt.Key_F2)
    edit=grid.cell_editor[0]
    edit.setPlainText('3')
    qtbot.keyClick(edit,Qt.Key_Tab)
    assert grid.currentColumn()==1
    assert grid_rows(block['content'])[1][0]=='3'
    qtbot.keyClick(grid,Qt.Key_Delete)
    assert grid_rows(block['content'])[1]==['3','']
    assert w.controller.history.index==2


def test_grid_insert_and_remove_multiple_rows(qtbot):
    g=Grid([['A','B'],['1','2'],['3','4']],True)
    qtbot.addWidget(g)
    g.setCurrentCell(1,1)
    g.mutate('left')
    assert g.values()[1]==['1','','2']
    g.setRangeSelected(QTableWidgetSelectionRange(0,0,1,2),True)
    g.mutate('drop_row')
    assert g.values()==[['A','','B'],['3','','4']]


def test_inline_grid_selection_leaves_with_focus(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path),False)
    def clean(obj):
        for s in obj.sessions:s.controller.saved=s.controller.data
        obj.config.values['close_to_tray']=False
    qtbot.addWidget(w,before_close_func=clean)
    w.show()
    w.activateWindow()
    w.controller.load(parse_md('# Demo\n## A\n**Grid**\n| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |\n\n**Text**\nhello'))
    w.render()
    table,body=w.controller.data['text_blocks']
    cards=w.panes['text_blocks'].cards
    g=cards[table['id']].grid
    editor=cards[body['id']].editor
    qtbot.waitUntil(w.isActiveWindow)
    g.setFocus()
    g.setRangeSelected(QTableWidgetSelectionRange(1,0,2,1),True)
    assert len(g.selectedItems())==4
    editor.setFocus()
    assert not g.selectedRanges()
    g.setFocus()
    g.begin_cell(1,0)
    assert g.selectedRanges()
    g.cell_editor[0].setPlainText('changed')
    editor.setFocus()
    assert not g.selectedRanges() and g.item(1,0).text()=='changed'
    g.setFocus()
    g.selectAll()
    w.new()
    w.tabs.setCurrentIndex(0)
    assert not g.selectedRanges()


def test_grid_copy_reads_only_selection(qtbot,monkeypatch):
    g=Grid([['A','B'],['1','2'],['3','4']],True)
    qtbot.addWidget(g)
    g.setRangeSelected(QTableWidgetSelectionRange(1,0,2,0),True)
    monkeypatch.setattr(g,'values',lambda: (_ for _ in ()).throw(AssertionError('whole table read')))
    g.copy()
    assert clipboard_rows(QApplication.clipboard().mimeData())==[['1'],['3']]


def test_grid_same_cell_history_then_range_mutation(qtbot):
    g=Grid([['head'],['original']],True)
    qtbot.addWidget(g)
    for value in ('first','second'):
        g.begin_cell(1,0,value)
        g.finish_cell()
    for redo,expected in [(False,'first'),(False,'original'),(True,'first'),(True,'second')]:
        g.history_step(redo)
        assert g.values()[1][0]==g.item(1,0).text()==expected
    g.item(1,0).setText('direct')
    assert g.values()[1][0]=='direct'
    g.setCurrentCell(1,0)
    g.mutate('clear')
    g.history_step(False)
    assert g.item(1,0).text()=='direct'
