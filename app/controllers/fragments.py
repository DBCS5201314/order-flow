"""Card fragments contain no project metadata, history or machine state."""
from collections import defaultdict
from copy import deepcopy
from app.models.document import blank, uid, validate, DocumentError
from app.storage.structured import grid_rows, grid_text, render_profile
from app.storage.config_export import render_config
from app.services.i18n import tr

ORDERS, TEXT, NOTES = GROUPS = ('orders','text_blocks','notes')
FIELDS = {'id','name','expanded','color','parent_id','order_id','content',
          'editor_height','of_image','of_table','of_root'}


def outline(data, visible=False):
    children = defaultdict(list)
    for order in data[ORDERS]:
        children[order.get('parent_id')].append(order)
    def walk(parent):
        for node in children[parent]:
            yield node
            if not visible or node['expanded']:
                yield from walk(node['id'])
    return walk(None)


def collect(data, group, ids, mode='full'):
    """Keep visual order and visit the children of selected parents only once."""
    ids=set(ids)
    part={k:[] for k in GROUPS}
    if group==ORDERS:
        included=set()
        for item in outline(data):
            parent=item.get('parent_id')
            if item['id'] in ids or parent in included:
                node=item.copy()
                if parent not in included:node.pop('parent_id',None)
                included.add(node['id'])
                part[ORDERS].append(node)
        if mode!='outline':
            part[TEXT]=[x.copy() for x in data[TEXT] if x['order_id'] in included]
    else:
        for x in data[group]:
            if x['id'] in ids:
                item=x.copy()
                item.pop('order_id',None)
                part[group].append(item)
    if not part[group] or not ids.issubset({x['id'] for x in part[group]}):
        raise DocumentError(tr('选中的卡片已改变，请重新选择。'))
    if mode=='template':
        for x in part[TEXT]:
            x.pop('of_image',None)
            if x.get('of_table'):
                head=grid_rows(x['content'])[0]
                x['content']=grid_text([head,['']*len(head)])
            else:x['content']=''
    return deepcopy(part)


def primary(part):
    return next(g for g in GROUPS if part[g])


def roots(part):
    return [x for x in part[primary(part)] if not x.get('parent_id')]


def as_document(part):
    doc=blank()
    doc.update(deepcopy(part))
    doc['metadata']['name']=roots(part)[0]['name']
    if not doc[ORDERS] and doc[TEXT]:
        parent=uid()
        doc[ORDERS].append(dict(id=parent,name=tr('文本栏'),expanded=True))
        for x in doc[TEXT]:x['order_id']=parent
    return validate(doc)


def portable(part):
    # Extension keys can contain non-JSON values or private application state.
    ids={x['id']:uid() for g in GROUPS for x in part[g]}
    return {g:[{k:ids.get(v,v) if k in ('id','order_id','parent_id') else v
                for k,v in x.items() if k in FIELDS} for x in part[g]] for g in GROUPS}


def validate_fragment(part):
    if not isinstance(part,dict) or set(part)!=set(GROUPS) or not any(part.values()):
        raise ValueError()
    for group,items in part.items():
        if not isinstance(items,list) or len(items)>50000:raise ValueError()
        for x in items:
            if not isinstance(x,dict) or set(x)-FIELDS:raise ValueError()
            if group!=ORDERS and 'parent_id' in x:raise ValueError()
            if (group!=TEXT or not part[ORDERS]) and 'order_id' in x:raise ValueError()
            if group==ORDERS and ('content' in x or 'editor_height' in x):raise ValueError()
            for flag in ('of_table','of_image','of_root'):
                if flag in x and (type(x[flag]) is not bool or group!=(ORDERS if flag=='of_root' else TEXT)):
                    raise ValueError()
    if part[NOTES] and (part[ORDERS] or part[TEXT]):raise ValueError()
    as_document(part)
    for x in part[TEXT]:
        if x.get('of_table') and (x.get('of_image') or not grid_rows(x['content'])):raise ValueError()
        if x.get('of_image'):
            from app.views.transfer import decode_picture
            decode_picture(x['content'],64)
    return part


def readable(part, fmt, notes_title):
    if fmt=='names':
        return '\n'.join(x['name'] for x in roots(part))
    doc=as_document(part)
    for item in doc[TEXT]:
        if item.get('of_image'):
            item['content']=''
            item.pop('of_image')
    if fmt=='md':return render_profile(doc,notes_title=notes_title)
    if fmt=='toml':return render_config(doc)
    lines=[]
    blocks=defaultdict(list)
    for x in doc[TEXT]:blocks[x['order_id']].append(x)
    depth={None:-1}
    for x in outline(doc):
        level=depth[x['id']]=depth[x.get('parent_id')]+1
        if part[ORDERS]:lines.append('  '*level+x['name'])
        for block in blocks[x['id']]:lines.extend([block['name'],block['content']])
    for note in doc[NOTES]:lines.extend([note['name'],note['content']])
    return '\n'.join(lines)


def remove(doc,part):
    for group in GROUPS:
        ids={x['id'] for x in part[group]}
        if ids:doc[group]=[x for x in doc[group] if x['id'] not in ids]


def insert(doc,part,group,after,parent,child=False,move=False):
    """Apply to a detached candidate. Only an in-place move reuses IDs."""
    source=primary(part)
    data=deepcopy(part)
    ids={x['id']:x['id'] if move else uid() for g in GROUPS for x in data[g]}
    if move:
        if after in ids or (source==ORDERS and group!=ORDERS and parent in ids):
            raise DocumentError(tr('不能将卡片移到自身或其子项中。'))
        remove(doc,part)
    if source==ORDERS:
        if group!=ORDERS:after=parent
        group=ORDERS
        target=next((x for x in doc[group] if x['id']==after),None)
        if child and target is None:raise DocumentError(tr('请先选择条例'))
        parent=target['id'] if child else target.get('parent_id') if target else None
        if child:
            target['expanded']=True
            after=None
        for x in data[ORDERS]:
            dest=ids.get(x.get('parent_id'),parent)
            if dest:x['parent_id']=dest
            else:x.pop('parent_id',None)
        for x in data[TEXT]:x['order_id']=ids[x['order_id']]
    else:
        if child:raise DocumentError(tr('只有条例可以粘贴为子级。'))
        if group==ORDERS:
            parent=after or parent
            group,after=source,None
        if source!=group:
            if any(x.get('of_table') or x.get('of_image') for x in data[source]):
                raise DocumentError(tr('图片和表格请粘贴到文本栏。'))
            if move:ids={key:uid() for key in ids}
            data[group],data[source]=data[source],[]
        if group==TEXT:
            if not parent:
                parent=uid()
                doc[ORDERS].append(dict(id=parent,name=tr('新建条例'),expanded=True))
            for x in data[group]:x['order_id']=parent
        else:
            for x in data[group]:x.pop('order_id',None)
    for g in GROUPS:
        for x in data[g]:x['id']=ids[x['id']]
        if data[g]:
            pos=next((i+1 for i,x in enumerate(doc[g]) if g==group and x['id']==after),len(doc[g]))
            doc[g][pos:pos]=data[g]
    validate(doc)
    first=data[group][0]['id']
    return group,first,first if group==ORDERS else parent
