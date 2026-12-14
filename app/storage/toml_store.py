"""Lossless known-field overlay on the original TOML syntax tree."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import os
import tempfile
import tomlkit
from app.models.document import validate, DocumentError, now, clone, uid

MAX_FILE_BYTES = 64 * 1024 * 1024
FIELDS = {
    'orders': {'id','name','parent_id','expanded','color'},
    'text_blocks': {'id','name','order_id','content','expanded','color','editor_height'},
    'notes': {'id','name','content','expanded','color','editor_height'},
}


class ConflictError(DocumentError):
    pass


def fingerprint(path):
    try:
        return sha256(Path(path).read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def parse(text):
    try:
        syntax = tomlkit.parse(text)
        data = syntax.unwrap()
        validate(data)
        return data, syntax
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError(f'TOML 语法或编码错误：{exc}') from exc


def read(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise DocumentError('文件超过 64 MiB 安全限制')
    return parse(path.read_text(encoding='utf-8-sig'))


def serialize(data, original=None):
    validate(data)
    tree = deepcopy(original) if original is not None else tomlkit.document()
    meta = tree.get('metadata')
    if meta is None:
        tree['metadata'] = tomlkit.table()
        meta = tree['metadata']
    for key, value in data['metadata'].items():
        meta[key] = value
    for group, known in FIELDS.items():
        old = {x.get('id'): x for x in tree.get(group, [])}
        array = tomlkit.aot()
        for item in data[group]:
            table = deepcopy(old[item['id']]) if item['id'] in old else tomlkit.table()
            for key in known:
                if key in table and key not in item:
                    del table[key]
            for key, value in item.items():
                table[key] = value
            array.append(table)
        tree[group] = array if data[group] else []
    # Preserve extension tables and comments from the original document.
    for key, value in data.items():
        if key not in ('metadata', *FIELDS) and key not in tree:
            tree[key] = value
    return tomlkit.dumps(tree)


def atomic_write(path, text, expected=None):
    path = Path(path)
    temp = None
    try:
        fd, temp = tempfile.mkstemp(prefix='.order-flow-', suffix='.tmp', dir=path.parent)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        candidate, verified_syntax = read(temp)
        if expected is None:
            expected, _ = parse(text)
        if candidate != expected:
            raise DocumentError('临时文件校验不一致')
        os.replace(temp, path)
        return verified_syntax
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


class Store:
    def __init__(self):
        self.path = None
        self.syntax = None
        self.signature = None

    def open(self, path):
        # Hash the exact bytes parsed; avoid a read/hash race accepting newer bytes.
        path = Path(path)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise DocumentError('文件超过 64 MiB 安全限制')
        raw = path.read_bytes()
        data, syntax = parse(raw.decode('utf-8-sig'))
        self.path, self.syntax, self.signature = path, syntax, sha256(raw).hexdigest()
        return data

    def save(self, data, path=None, save_as=False, force=False, backup=None):
        target = Path(path) if path else self.path
        if target is None:
            raise DocumentError('请先选择保存路径')
        if self.path and target.resolve() == self.path.resolve() and not force and fingerprint(target) != self.signature:
            raise ConflictError('文件已被外部修改、删除或替换')
        # Never convert or overwrite an unrelated / newer-format TOML, including
        # Save As and a force choice after an external replacement.
        same_target = bool(self.path and target.resolve() == self.path.resolve())
        if target.exists() and (not same_target or (force and fingerprint(target) != self.signature)):
            read(target)
        candidate = clone(data)
        if save_as:
            candidate['metadata']['document_id'] = uid()
        candidate['metadata']['name'] = target.stem
        candidate['metadata']['saved_at'] = now()
        text = serialize(candidate, self.syntax)
        if backup and target.exists():
            backup(target)
        # Check again after serialization / backup to narrow the conflict window.
        if self.path and target.resolve() == self.path.resolve() and not force and fingerprint(target) != self.signature:
            raise ConflictError('保存前检测到新的外部修改')
        verified_syntax = atomic_write(target, text, candidate)
        self.path, self.syntax = target, verified_syntax
        self.signature = sha256(text.encode('utf-8')).hexdigest()
        return candidate
