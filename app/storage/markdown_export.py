"""Compact, one-way Markdown export. Internal IDs and presentation never leave the model."""
from collections import defaultdict
import os
from pathlib import Path
import re
import tempfile
from app.models.document import validate


def _label(value):
    # Names remain single-line literal text inside Markdown headings/emphasis.
    value = ' '.join(value.splitlines())
    return re.sub(r'([\\`*_{}\[\]<>#!|~])',r'\\\1',value)


def render_markdown(data, title=None, notes_title='便签'):
    validate(data)
    sections = ['# '+_label(data['metadata']['name'] if title is None else title)]
    children, blocks = defaultdict(list), defaultdict(list)
    for item in data['orders']:
        children[item.get('parent_id')].append(item)
    for item in data['text_blocks']:
        blocks[item['order_id']].append(item)
    stack = [(item,1) for item in reversed(children[None])]
    while stack:
        item,depth = stack.pop()
        # Keep deeper outlines recoverable without adding visible title prefixes.
        marker = f' <!-- order-flow-depth: {depth} -->' if depth>5 else ''
        sections.append('#'*min(depth+1,6)+' '+_label(item['name'])+marker)
        for block in blocks[item['id']]:
            sections.append('**'+_label(block['name'])+'**')
            if block['content']:
                sections.append(block['content'])
        stack.extend((child,depth+1) for child in reversed(children[item['id']]))
    if data['notes']:
        sections.extend(['---','## '+_label(notes_title)])
        for note in data['notes']:
            sections.append('### '+_label(note['name']))
            if note['content']:
                sections.append(note['content'])
    return '\n\n'.join(sections)+'\n'


def write_markdown(path, text):
    """Write UTF-8 atomically, preserving an existing export if any step fails."""
    path = Path(path)
    temporary = None
    raw = text.encode('utf-8')
    try:
        fd,temporary = tempfile.mkstemp(prefix='.order-flow-md-',suffix='.tmp',dir=path.parent)
        with os.fdopen(fd,'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if Path(temporary).read_bytes() != raw:
            raise OSError('Markdown verification failed')
        os.replace(temporary,path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
