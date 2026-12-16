"""Order Flow Markdown profile. Keep table text readable for v1 file readers."""
import re
from app.models.document import blank, uid, validate, DocumentError

COLORS = dict(zip('blue cyan green yellow orange red purple gray'.split(),
                  '#8DCBFF #80E3E6 #9CE7BA #FFE189 #FFC69B #FFA6B7 #C5B4FF #CDD9E9'.split()))
TAG = re.compile(r'\s*<!--\s*(?:color:\s*)?(#[a-fA-F0-9]{6}|[a-zA-Z]+)\s*-->\s*$')
HEADING = re.compile(r'^(#{1,6})\s+(.+)$')
CARD = re.compile(r'^\*\*(.+)\*\*$')


def grid_text(grid):
    def cell(v):
        return v.replace('\\','\\\\').replace('|','\\|').replace('\n','\\n')
    def line(row):
        return '| '+' | '.join(map(cell,row))+' |'
    return '\n'.join([line(grid[0]),line(['---']*len(grid[0])),*map(line,grid[1:])])


def grid_rows(text):
    lines=text.splitlines()
    if len(lines)<2 or not all(x.strip().startswith('|') and x.strip().endswith('|') for x in lines):
        return None
    if not re.fullmatch(r'\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*',lines[1]):
        return None
    def row(line):
        parts=[]
        token=[]
        escaped=False
        for ch in line.strip()[1:]:
            if escaped:
                token.append({'n':'\n','|':'|','\\':'\\'}.get(ch,'\\'+ch))
                escaped=False
            elif ch=='\\':escaped=True
            elif ch=='|':
                value=''.join(token)
                if value.startswith(' '):value=value[1:]
                if value.endswith(' '):value=value[:-1]
                parts.append(value)
                token.clear()
                if len(parts)>100:raise DocumentError('Too many columns')
            else:token.append(ch)
        if token or escaped:raise DocumentError('Invalid table ending')
        return parts
    n=len(row(lines[1]))
    if not 1<=n<=100 or len(lines)>10002 or n*len(lines)>50000:
        raise DocumentError('Invalid table size')
    rows=[row(line) for i,line in enumerate(lines) if i!=1]
    if any(len(r)!=n for r in rows):
        raise DocumentError('Inconsistent columns')
    return rows


def _remove_legacy_numbers(items):
    # Only remove a complete, sequential outline. Never guess on mixed titles.
    paths = {}
    counts = {}
    names = []
    for item in items:
        parent = item.get('parent_id')
        counts[parent] = counts.get(parent, 0) + 1
        path = paths.get(parent, '') + str(counts[parent])
        paths[item['id']] = path + '.'
        prefix, _, name = item['name'].partition(' ')
        if prefix != path or not name.strip():
            return
        names.append(name)
    for item, name in zip(items, names):
        item['name'] = name


def parse_md(text, *, strip_numbers=False):
    data=blank()
    trail=[]
    notes=False
    body=[]
    active=None
    fence=None
    lines=text.lstrip('\ufeff').splitlines()
    def finish():
        if active is None:return
        content='\n'.join(body).strip('\n')
        active['content']=content
        if 'order_id' in active and grid_rows(content):
            active['of_table']=True
        body.clear()
    title=None
    for i,line in enumerate(lines):
        if fence:
            body.append(line)
            if re.fullmatch(re.escape(fence[0])+'{'+str(len(fence))+',}\\s*',line):fence=None
            continue
        if active is not None and (start:=re.match(r'^`{3,}|^~{3,}',line)):
            fence=start[0]
            body.append(line)
            continue
        if line.strip()=='---' and any(s.strip() for s in lines[i+1:i+3]):
            nxt=next((s.strip() for s in lines[i+1:i+3] if s.strip()),'')
            if nxt in ('## 便签','## Notes'):
                finish()
                active=None
                notes=True
                continue
        tag=TAG.search(line) if line.startswith(('#','**')) else None
        head=TAG.sub('',line).rstrip() if line.startswith(('#','**')) else line.rstrip()
        h=HEADING.match(head)
        card=CARD.match(head)
        if not h and not card:
            if active is not None:
                body.append(line[1:] if line.startswith('\\') else line)
            elif line.strip():
                raise DocumentError(f'Line {i+1}: expected a heading or **card title**')
            continue
        finish()
        active=None
        name=(h[2] if h else card[1]).strip()
        if not name:raise DocumentError(f'Line {i+1}: empty title')
        depth=len(h[1])-1 if h else 0
        if depth==5 and not notes:
            marker=re.fullmatch(r'(.+) <!-- order-flow-depth: ([1-9][0-9]{0,8}) -->',name)
            if marker and int(marker[2])>5:
                name,depth=marker[1],int(marker[2])
        item=dict(id=uid(),name=name,expanded=True)
        if tag:
            token=tag[1].lower()
            if not token.startswith('#') and token not in COLORS:raise DocumentError(f'Line {i+1}: unknown color')
            item['color']=COLORS.get(token,token.upper())
        if h and len(h[1])==1:
            if title or trail or notes:raise DocumentError('Expected one project title')
            title=data['metadata']['name']=name
        elif not title:
            raise DocumentError('Start with # Project')
        elif notes:
            if h and len(h[1])==2 and name in ('便签','Notes'):continue
            if not h or len(h[1])!=3:raise DocumentError(f'Line {i+1}: expected ### Note')
            data['notes'].append(item)
            active=item
        elif h:
            if depth>len(trail)+1:raise DocumentError(f'Line {i+1}: missing parent')
            del trail[depth-1:]
            if trail:item['parent_id']=trail[-1]
            trail.append(item['id'])
            data['orders'].append(item)
        elif trail:
            item['order_id']=trail[-1]
            data['text_blocks'].append(item)
            active=item
        else:
            raise DocumentError(f'Line {i+1}: missing order')
    finish()
    if not title or fence:raise DocumentError('Missing title or unclosed code fence')
    if strip_numbers:
        _remove_legacy_numbers(data['orders'])
        _remove_legacy_numbers(data['notes'])
    return validate(data)


def render_profile(data,title=None,notes_title='便签'):
    from collections import defaultdict
    validate(data)
    children,blocks=defaultdict(list),defaultdict(list)
    for x in data['orders']:children[x.get('parent_id')].append(x)
    for x in data['text_blocks']:blocks[x['order_id']].append(x)
    out=['# '+(title or data['metadata']['name'])]
    def label(x):
        return ' <!-- color: '+x['color']+' -->' if x.get('color') else ''
    def content(x):
        if not x['content']:return
        lines=[]
        for s in x['content'].split('\n'):
            if s.startswith(('\\','#','**','```','~~~','---')):s='\\'+s
            lines.append(s)
        out.append('\n'.join(lines))
    def walk(parent,depth):
        for x in children[parent]:
            if depth>6:raise DocumentError('Markdown supports up to five order levels')
            out.append('#'*depth+' '+x['name']+label(x))
            for b in blocks[x['id']]:
                out.append('**'+b['name']+'**'+label(b))
                content(b)
            walk(x['id'],depth+1)
    walk(None,2)
    if data['notes']:
        out.extend(['---','## '+notes_title])
        for n in data['notes']:
            out.append('### '+n['name']+label(n))
            content(n)
    return '\n\n'.join(out)+'\n'
