from PySide6.QtCore import QObject, Signal
from app.models.document import blank, clone, uid, validate, DocumentError, MIN_EDITOR_HEIGHT, MAX_EDITOR_HEIGHT
from app.commands.history import History, MISSING


class Controller(QObject):
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.data = blank()
        self.history = History()
        self.selected = None
        self.saved = clone(self.data)
        self.active = True
        self.edit_policy = None
        self.transition_policy = None
        self.after_field = None
        self.after_structure = None
        self.undo_handler = None
        self.pair_handler = None
        self.dirty_handler = None

    @property
    def saved(self):
        return self._saved

    @saved.setter
    def saved(self,value):
        self._saved = value
        self.force_dirty = False

    @property
    def dirty(self):
        if self.dirty_handler is not None:
            return self.dirty_handler()
        # Elapsed time and save metadata do not independently prompt for save.
        def content(d):
            return {k: v for k, v in d.items() if k != 'metadata'}
        return self.force_dirty or content(self.data) != content(self.saved)

    def load(self, data):
        validate(data)
        self.data, self.saved = clone(data), clone(data)
        self.history = History()
        self.active = True
        self.selected = data['orders'][0]['id'] if data['orders'] else None
        self.changed.emit('structure')

    def item(self, group, ident):
        return next((x for x in self.data[group] if x['id'] == ident), None)

    def siblings(self, group, ident):
        item = self.item(group, ident)
        if not item:
            return []
        field = 'parent_id' if group == 'orders' else 'order_id' if group == 'text_blocks' else None
        return [x for x in self.data[group] if field is None or x.get(field) == item.get(field)]

    def transact(self, label, action, key=None, kind='structure'):
        if self.edit_policy is not None and not self.edit_policy('structure',None,None,None):
            return
        before = clone(self.data)
        selected_before = self.selected
        try:
            action()
            validate(self.data)
            if self.transition_policy is not None and not self.transition_policy(before,self.data):
                self.data = before
                self.selected = selected_before
                return
        except Exception:
            self.data = before
            self.selected = selected_before
            raise
        if before != self.data:
            self.history.push(before, self.data, label, key)
            if self.after_structure is not None:self.after_structure(before,self.data)
            self.changed.emit(kind)

    def duplicate(self, ident=None):
        import re
        ident=ident or self.selected
        root=self.item('orders',ident)
        if not root:return
        used={x['name'] for x in self.siblings('orders',ident)}
        stem=re.sub(r'[0-9]+$','',root['name']) or root['name']
        n=1
        while stem+str(n) in used:n+=1
        ids={x:uid() for x in self.descendants(ident)|{ident}}
        def copy_branch():
            orders=self.data['orders']
            copies=[]
            for item in orders:
                if item['id'] not in ids:continue
                new=clone(item)
                new['id']=ids[item['id']]
                if item is root:new['name']=stem+str(n)
                else:new['parent_id']=ids[item['parent_id']]
                copies.append(new)
            pos=orders.index(root)+1
            orders[pos:pos]=copies
            blocks=self.data['text_blocks']
            blocks.extend([dict(clone(b),id=uid(),order_id=ids[b['order_id']])
                           for b in blocks if b['order_id'] in ids])
            self.selected=ids[ident]
        self.transact('Duplicate',copy_branch)
        if self.selected==ids[ident]:return self.selected

    def add(self, group, parent=None, after=None, name=None, expanded=True):
        item = dict(id=uid(), name=name or {'orders':'新建条例','text_blocks':'新建文本','notes':'新建便签'}[group], expanded=expanded)
        if group == 'orders' and parent:
            if not self.item('orders',parent):
                raise DocumentError('目标父条例不存在')
            item['parent_id'] = parent
        elif group == 'text_blocks':
            if not self.item('orders', parent):
                raise DocumentError('请先选择条例')
            item.update(order_id=parent, content='')
        elif group == 'notes':
            item['content'] = ''
        def action():
            items = self.data[group]
            if after:
                pos = next(i for i, x in enumerate(items) if x['id'] == after) + 1
                items.insert(pos, item)
            else:
                items.append(item)
            if group == 'orders':
                self.selected = item['id']
                if parent:
                    self.item('orders', parent)['expanded'] = True
        self.transact('新建卡片', action, kind=group)
        return item['id']

    def update(self, group, ident, field, value):
        if self.edit_policy is not None and not self.edit_policy('field',group,ident,field):
            return
        if field == 'name' and not value.strip():
            return
        item = self.item(group, ident)
        if not item:
            return
        # Frequent editor changes validate only their field; the full boundary is
        # still checked for every structural operation and every disk write.
        import re
        from app.models.document import MAX_CONTENT
        if field not in ('name','content','color','editor_height'):
            raise DocumentError('不允许修改此字段')
        if field in ('name','content') and not isinstance(value,str):
            raise DocumentError('名称和正文必须是文本')
        if field == 'content' and len(value) > MAX_CONTENT:
            raise DocumentError('正文超过安全限制')
        if field == 'color' and value is not None and not re.fullmatch(r'#[0-9a-fA-F]{6}',value):
            raise DocumentError('无效颜色')
        if field == 'editor_height' and value is not None and (type(value) is not int or not MIN_EDITOR_HEIGHT <= value <= MAX_EDITOR_HEIGHT):
            raise DocumentError('无效正文高度')
        before = item.get(field,MISSING)
        after = MISSING if value is None else value
        if before == after:
            return
        if value is None:
            item.pop(field,None)
        else:
            item[field] = value
        self.history.field(group,ident,field,before,after)
        if self.after_field is not None:
            self.after_field(group,ident,field,before,after)
        self.changed.emit('content' if field in ('name','content','editor_height') else f'color:{group}:{ident}')

    def descendants(self, ident):
        children = {}
        for x in self.data['orders']:
            children.setdefault(x.get('parent_id'), []).append(x['id'])
        result, pending = set(), list(children.get(ident, []))
        while pending:
            child = pending.pop()
            if child not in result:
                result.add(child)
                pending.extend(children.get(child, []))
        return result

    def delete(self, group, ident):
        def action():
            ids = self.descendants(ident) | {ident} if group == 'orders' else {ident}
            if group == 'orders':
                siblings = self.siblings(group, ident)
                index = next(i for i, x in enumerate(siblings) if x['id'] == ident)
                remaining = [x for x in siblings if x['id'] != ident]
                fallback = remaining[min(index, len(remaining)-1)]['id'] if remaining else self.item(group, ident).get('parent_id')
                self.data['text_blocks'] = [x for x in self.data['text_blocks'] if x['order_id'] not in ids]
                if self.selected in ids:
                    self.selected = fallback
            self.data[group] = [x for x in self.data[group] if x['id'] not in ids]
        self.transact('删除卡片及子树', action, kind=group)

    def reorder(self, group, ident, target, after=False):
        if ident == target:
            return
        siblings = self.siblings(group, ident)
        if target not in [x['id'] for x in siblings]:
            raise DocumentError('只能在同级列表中拖动排序')
        def action():
            items = self.data[group]
            source = self.item(group, ident)
            items.remove(source)
            pos = next(i for i, x in enumerate(items) if x['id'] == target)
            items.insert(pos + int(after), source)
        self.transact('同级排序', action, kind=group)

    def move_step(self, group, ident, delta):
        siblings = self.siblings(group, ident)
        index = next(i for i, x in enumerate(siblings) if x['id'] == ident)
        if 0 <= index + delta < len(siblings):
            self.reorder(group, ident, siblings[index+delta]['id'], delta > 0)

    def reparent(self, ident, parent, after=None):
        if parent == ident or parent in self.descendants(ident):
            raise DocumentError('不能移动到自身或后代条例')
        if parent and not self.item('orders', parent):
            raise DocumentError('目标父条例不存在')
        def action():
            item = self.item('orders', ident)
            if parent:
                item['parent_id'] = parent
                self.item('orders', parent)['expanded'] = True
            else:
                item.pop('parent_id', None)
            self.data['orders'].remove(item)
            if after:
                pos = next(i for i, x in enumerate(self.data['orders']) if x['id'] == after) + 1
                self.data['orders'].insert(pos, item)
            else:
                self.data['orders'].append(item)
        self.transact('调整条例层级', action, kind='orders')

    def select(self, ident):
        self.history.barrier()
        self.selected = ident
        self.changed.emit('selection')

    def expand(self, group, ident, expanded):
        self.item(group, ident)['expanded'] = expanded
        if group == 'orders' and not expanded and self.selected in self.descendants(ident):
            self.selected = ident
        self.history.barrier()
        self.changed.emit(f'expand:{group}:{ident}')

    def undo(self, redo=False, paired=False):
        if self.undo_handler is not None:
            self.undo_handler(redo)
            return
        index=self.history.index-(not redo)
        if not paired and self.pair_handler and 0<=index<len(self.history.entries):
            entry=self.history.entries[index]
            if 'move_token' in entry and not self.pair_handler(self,entry,redo):
                return
        state = self.history.redo(self.data) if redo else self.history.undo(self.data)
        if state:
            state['metadata'] = clone(self.data['metadata'])
            self.data = state
            if not self.item('orders', self.selected):
                self.selected = self.data['orders'][0]['id'] if self.data['orders'] else None
            self.changed.emit('structure')
