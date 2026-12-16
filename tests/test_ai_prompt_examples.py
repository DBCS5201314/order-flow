from app.views.main_window import MainWindow
from app.services.config import Config
import pytest
from PySide6.QtWidgets import QApplication
from app.views.local_tools import copy_prompt
from app.views.transfer import exchange_import
from app.storage.structured import grid_rows, COLORS


@pytest.mark.parametrize('lang,start,end', [
    ('zh_CN','示例开始','示例结束'),
    ('en','Example begins','Example ends'),
])
def test_copied_prompt_is_localized_and_example_imports(qtbot,tmp_path,lang,start,end):
    window=MainWindow(Config(tmp_path),False)
    qtbot.addWidget(window)
    window.switch_language(lang)
    copy_prompt(window)
    prompt=QApplication.clipboard().text()
    assert 'name: order-flow' not in prompt
    example=prompt.split(start+'\n',1)[1].split('\n'+end,1)[0]
    data=exchange_import(example,'md','Example')
    parent,child,sibling=data['orders']
    assert child['parent_id']==parent['id'] and not sibling.get('parent_id')
    assert parent['color']==COLORS['blue']
    intro,table,risk,task=data['text_blocks']
    assert [b['order_id'] for b in data['text_blocks']]==[parent['id'],child['id'],child['id'],sibling['id']]
    assert table['of_table'] and len(grid_rows(table['content']))==3
    assert risk['color']==COLORS['red'] and task['color']==COLORS['orange']
    note,=data['notes']
    assert note['color']=='#FFE189' and note['content']
