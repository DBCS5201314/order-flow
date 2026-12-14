from copy import deepcopy
import pytest
from app.controllers.document import Controller
from app.models.document import validate, DocumentError, uid, blank


def test_tree_order_move_and_atomic_subtree_undo():
    c = Controller()
    root = c.add('orders')
    child = c.add('orders',root)
    grandchild = c.add('orders',child)
    text = c.add('text_blocks',grandchild)
    c.update('text_blocks',text,'content','中文\n😀  \t')
    c.update('orders',child,'color','#548D65')
    note = c.add('notes')
    c.add('orders')
    original = deepcopy(c.data)
    c.delete('orders',root)
    assert not c.data['text_blocks']
    assert c.item('notes',note)
    c.undo()
    assert c.data == original
    c.undo(True)
    assert c.item('orders',root) is None


def test_reorder_parenting_and_reject_cross_level():
    c = Controller()
    a,b,d = [c.add('orders') for _ in range(3)]
    child = c.add('orders',a)
    c.reorder('orders',d,a)
    assert [x['id'] for x in c.siblings('orders',a)] == [d,a,b]
    before = deepcopy(c.data)
    with pytest.raises(DocumentError): c.reorder('orders',child,b)
    assert c.data == before
    with pytest.raises(DocumentError): c.reparent(a,child)
    assert c.data == before
    c.reparent(child,None,a)
    assert [x['id'] for x in c.siblings('orders',a)] == [d,a,child,b]
    c.reparent(child,b)
    assert c.item('orders',child)['parent_id'] == b
    c.undo()
    assert 'parent_id' not in c.item('orders',child)


def test_text_notes_isolation_stable_ids_and_insert_order():
    c = Controller()
    a,b = c.add('orders'),c.add('orders')
    x,y = c.add('text_blocks',a),c.add('text_blocks',b)
    z = c.add('text_blocks',a,after=x)
    assert [i['id'] for i in c.siblings('text_blocks',x)] == [x,z]
    c.update('orders',a,'name','允许重名')
    c.update('orders',b,'name','允许重名')
    with pytest.raises(DocumentError): c.reorder('text_blocks',x,y)
    note = c.add('notes')
    c.update('notes',note,'content','独立')
    c.delete('orders',a)
    assert c.item('text_blocks',y)
    assert c.item('notes',note)['content'] == '独立'


def test_merged_typing_and_structure_chronology():
    c = Controller()
    note = c.add('notes')
    start = len(c.history.entries)
    for text in ['中','中文','中文😀']:
        c.update('notes',note,'content',text)
    assert len(c.history.entries) == start+1
    c.add('orders')
    c.undo()
    assert not c.data['orders'] and c.item('notes',note)['content'] == '中文😀'
    c.undo()
    assert c.item('notes',note)['content'] == ''
    c.undo(True)
    assert c.item('notes',note)['content'] == '中文😀'
    c.update('notes',note,'name','新名称')
    assert c.history.index == len(c.history.entries)


def test_collapse_hidden_selected_descendant():
    c = Controller()
    a = c.add('orders'); b = c.add('orders',a); d = c.add('orders',b)
    c.expand('orders',a,False)
    assert c.selected == a
    assert c.item('orders',b)['expanded']
    assert c.item('orders',d)


@pytest.mark.parametrize('mutation',[
    lambda d:d['metadata'].update(format='generic'),
    lambda d:d['metadata'].update(format_version=2),
    lambda d:d['metadata'].update(format_version=True),
    lambda d:d['metadata'].update(editing_seconds=-1),
    lambda d:d['metadata'].update(editing_seconds=True),
    lambda d:d['metadata'].update(created_at='2026-01-01'),
    lambda d:d['orders'][0].update(color='#xyzxyz'),
    lambda d:d['orders'][0].update(expanded=1),
    lambda d:d['orders'][0].update(parent_id=uid()),
    lambda d:d['orders'][0].update(parent_id=d['orders'][0]['id']),
    lambda d:d['orders'].append(deepcopy(d['orders'][0])),
    lambda d:d['text_blocks'].append(dict(id=uid(),name='x',expanded=True,content='',order_id=uid())),
    lambda d:d['notes'].append(dict(id=uid(),name='x',expanded=True,content='',editor_height=1)),
])
def test_validation_rejects_corruption(mutation):
    c = Controller(); c.add('orders'); data = deepcopy(c.data)
    mutation(data)
    with pytest.raises(DocumentError): validate(data)


def test_depth_guard_rolls_back():
    c = Controller()
    # Build once rather than create 129 history snapshots.
    data = blank(); parent = None
    for _ in range(130):
        item = dict(id=uid(),name='层',expanded=True)
        if parent: item['parent_id'] = parent
        data['orders'].append(item); parent = item['id']
    with pytest.raises(DocumentError,match='层'): validate(data)


def test_former_sentinel_string_is_valid_plaintext():
    c = Controller(); note = c.add('notes')
    c.update('notes',note,'content','__orderflow_missing_field__')
    c.undo(); assert c.item('notes',note)['content'] == ''
    c.undo(True); assert c.item('notes',note)['content'] == '__orderflow_missing_field__'


def test_failed_add_restores_selection():
    c = Controller(); a = c.add('orders')
    with pytest.raises(DocumentError): c.add('orders',uid())
    assert c.selected == a and len(c.data['orders']) == 1


def test_height_and_color_undo_and_history_bound():
    c = Controller(); note = c.add('notes')
    c.update('notes',note,'editor_height',240)
    c.update('notes',note,'color','#AABBCC')
    c.undo(); assert 'color' not in c.item('notes',note)
    c.undo(); assert 'editor_height' not in c.item('notes',note)
    c.undo(True); assert c.item('notes',note)['editor_height'] == 240
    for i in range(105): c.update('notes',note,'name',str(i))
    assert len(c.history.entries) <= 100
