"""One-way configuration export; never changes the Order Flow document."""
from collections import defaultdict
import os
from pathlib import Path
import tempfile
import tomlkit
from app.models.document import DocumentError, validate


def infer_value(content):
    """Recognize exactly one TOML value, never additional keys or tables."""
    try:
        parsed = tomlkit.parse('value = '+content)
        if list(parsed) == ['value']:
            value = parsed['value']
            # A regular table/AoT can only come from extra document syntax.
            if not isinstance(value,(tomlkit.items.Table,tomlkit.items.AoT)):
                return value
    except (ValueError,TypeError):
        pass
    return tomlkit.string(content)


def render_config(data):
    validate(data)
    tree = tomlkit.document()
    children, blocks = defaultdict(list), defaultdict(list)
    for item in data['orders']:
        children[item.get('parent_id')].append(item)
    for item in data['text_blocks']:
        blocks[item['order_id']].append(item)

    def add(target, name, value, path):
        if name in target:
            # Quoted path components distinguish literal dots in names.
            label = '.'.join(tomlkit.dumps({'key':x}).split('=',1)[1].strip() for x in (*path,name))
            raise DocumentError('配置键名或表名冲突：'+label)
        target.add(name,value)

    def order(item, target, path):
        name = item['name']
        if item.get('of_root') and not path:
            table=target
        else:
            table = tomlkit.table()
            add(target,name,table,path)
        path = (*path,name)
        for block in blocks[item['id']]:
            if block.get('of_table') is True:
                from app.storage.structured import grid_rows
                grid=grid_rows(block['content'])
                if not grid or len(set(grid[0]))!=len(grid[0]) or not all(grid[0]):
                    raise DocumentError('Table headers must be unique and nonempty')
                rows=tomlkit.aot()
                for cells in grid[1:]:
                    entry=tomlkit.table()
                    for key,value in zip(grid[0],cells):entry.add(key,infer_value(value))
                    rows.append(entry)
                add(table,block['name'],rows if len(grid)>1 else [],path)
            else:
                add(table,block['name'],infer_value(block['content']),path)
        for child in children[item['id']]:
            order(child,table,path)

    for item in children[None]:
        order(item,tree,())
    if data['notes']:
        notes = tomlkit.table()
        add(tree,'notes',notes,())
        for item in data['notes']:
            add(notes,item['name'],infer_value(item['content']),('notes',))
    result = tomlkit.dumps(tree)
    tomlkit.parse(result)
    return result


def write_config(path, text):
    """Validate ordinary TOML and atomically replace; no project-only schema."""
    tomlkit.parse(text)
    path = Path(path)
    raw = text.encode('utf-8')
    temporary = None
    try:
        fd,temporary = tempfile.mkstemp(prefix='.order-flow-config-',suffix='.tmp',dir=path.parent)
        with os.fdopen(fd,'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        verified = Path(temporary).read_bytes()
        if verified != raw:
            raise OSError('TOML export verification failed')
        tomlkit.parse(verified.decode('utf-8'))
        os.replace(temporary,path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
