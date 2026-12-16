"""Lossless known-field overlay on the original TOML syntax tree."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import os
import tempfile
from time import sleep
from app.storage.container import MAGIC
from app.storage.container import decode,encode,derive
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


def access_denied(error):
    return isinstance(error, PermissionError) or getattr(error, 'winerror', None) in (5, 32, 33)


def _commit_project(temp, target, baseline, digest):
    # A scanner or sync client may temporarily prevent an atomic rename on Windows.
    # Never unlink the destination or fall back to an in-place write.
    delays = iter((.05, .10, .20, .40, .65))
    retry = False
    while True:
        try:
            if retry and fingerprint(temp) != digest:
                raise DocumentError('临时文件校验不一致')
            if fingerprint(target) != baseline:
                raise ConflictError('保存前检测到新的外部修改')
            os.replace(temp, target)
            return
        except OSError as error:
            delay = next(delays, None)
            if delay is None or getattr(error, 'winerror', None) not in (5, 32, 33):
                raise
            sleep(delay)
            retry = True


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
    return decode(path.read_bytes())[:2]


def serialize(data, original=None):
    validate(data)
    tree = deepcopy(original) if original is not None else tomlkit.document()
    meta = tree.get('metadata')
    if meta is None:
        tree['metadata'] = tomlkit.table()
        meta = tree['metadata']
    if 'saved_at' in meta and 'saved_at' not in data['metadata']:
        del meta['saved_at']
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


def legacy_file(path):
    if not path or not Path(path).exists():return False
    with Path(path).open('rb') as source:
        return not source.read(5).startswith((MAGIC,b'PK'))


def preserve_legacy(target,expected):
    """Never replace or truncate a user's older-format copy."""
    raw=target.read_bytes()
    if sha256(raw).hexdigest()!=expected:raise ConflictError('升级前文件已更改')
    for number in range(1,1001):
        suffix='.v1' if number==1 else f'.v1-{number}'
        dest=target.with_name(target.stem+suffix+'.ofd')
        try:
            out=dest.open('xb')
        except FileExistsError:
            continue
        try:
            with out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            if fingerprint(dest)!=expected:raise DocumentError('旧版副本校验失败')
            return dest
        except Exception:
            dest.unlink(missing_ok=True)
            raise
    raise DocumentError('无法创建旧版副本')


class Store:
    def __init__(self):
        self.path = None
        self.syntax = None
        self.signature = None
        self.history = []
        self.secret = None
        self.legacy_copy = None

    def set_password(self,password):
        self.secret=derive(password) if password else None


    def open(self, path,password=None):
        # Hash the exact bytes parsed; avoid a read/hash race accepting newer bytes.
        path = Path(path)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise DocumentError('文件超过 64 MiB 安全限制')
        raw = path.read_bytes()
        data, syntax, history, secret = decode(raw,password,self.secret)
        self.history,self.secret=history,secret
        self.path, self.syntax, self.signature = path, syntax, sha256(raw).hexdigest()
        return data

    def save(self, data, path=None, save_as=False, force=False, backup=None):
        target = Path(path) if path else self.path
        if target is None:
            raise DocumentError('请先选择保存路径')
        if target.exists() and target.stat().st_size > MAX_FILE_BYTES:
            raise DocumentError('文件超过 64 MiB 安全限制')
        baseline = fingerprint(target)
        if self.path and target.resolve() == self.path.resolve() and not force and baseline != self.signature:
            raise ConflictError('文件已被外部修改、删除或替换')
        # Never convert or overwrite an unrelated / newer-format TOML, including
        # Save As and a force choice after an external replacement.
        same_target = bool(self.path and target.resolve() == self.path.resolve())
        if target.exists() and (not same_target or (force and baseline != self.signature)):
            read(target)
        candidate = clone(data)
        if save_as:
            candidate['metadata']['document_id'] = uid()
        candidate['metadata']['name'] = target.stem
        candidate['metadata']['saved_at'] = now()
        packed=target.suffix.lower()=='.ofd' or self.secret or self.history
        if packed:
            raw=encode(candidate,self.history,self.syntax,self.secret)
            if len(raw)>MAX_FILE_BYTES:raise DocumentError('文件超过 64 MiB 安全限制')
        else:
            text = serialize(candidate, self.syntax)
            raw=text.encode('utf-8')
        legacy=packed and legacy_file(target)
        if legacy and self.secret:
            raise DocumentError('请将加密项目另存为新文件 / Save the encrypted project to a new file')
        previous=baseline if legacy else None
        if backup and target.exists():
            backup(target)
        # Check again after serialization / backup to narrow the conflict window.
        if not packed and same_target and not force and fingerprint(target) != self.signature:
            raise ConflictError('保存前检测到新的外部修改')
        if packed:
            fd,tmp=tempfile.mkstemp(prefix='.order-flow-',suffix='.tmp',dir=target.parent)
            try:
                with os.fdopen(fd,'wb') as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                result,verified_syntax,versions,_=decode(Path(tmp).read_bytes(),secret=self.secret)
                if result!=candidate or versions!=self.history:raise DocumentError('临时文件校验不一致')
                saved_copy=preserve_legacy(target,previous) if legacy else None
                digest = sha256(raw).hexdigest()
                _commit_project(tmp, target, baseline, digest)
                self.legacy_copy=saved_copy
            except Exception:
                # Cleanup must not obscure a conflict or the original Windows error.
                try:
                    Path(tmp).unlink(missing_ok=True)
                except OSError:
                    pass
                raise
        else:
            verified_syntax = atomic_write(target, text, candidate)
        self.path, self.syntax = target, verified_syntax
        self.signature = digest if packed else sha256(raw).hexdigest()
        return candidate
