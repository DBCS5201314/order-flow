from copy import deepcopy
from pathlib import Path
import pytest
from app.controllers.document import Controller
from app.models.document import blank, DocumentError
from app.storage.toml_store import Store, parse, serialize, read, ConflictError
from app.services.config import Config
from app.services.safety import Safety


def sample():
    c = Controller(); root = c.add('orders'); child = c.add('orders',root)
    text = c.add('text_blocks',child)
    c.update('text_blocks',text,'content','  中文 😀\t\n\n"""\'\\路径\r\n<html> **x**  \n')
    c.add('notes')
    return c.data


def test_unicode_path_roundtrip_save_as_and_identity(tmp_path):
    path = tmp_path/'中文 😀.toml'
    store = Store(); data = sample()
    saved = store.save(data,path)
    assert read(path)[0] == saved
    original_bytes = path.read_bytes()
    identity = saved['metadata']['document_id']
    saved2 = store.save(saved,tmp_path/'副本.toml',save_as=True)
    assert saved2['metadata']['document_id'] != identity
    assert path.read_bytes() == original_bytes
    assert saved2['text_blocks'] == saved['text_blocks']
    assert store.path.name == '副本.toml'


def test_unknown_fields_and_comments_survive_edit_and_reorder(tmp_path):
    data = sample(); text = serialize(data)
    text = '# 文档注释\n' + text.replace('format = "order-flow"','format = "order-flow" # 保留行内注释\nextension = "扩展"')
    text += '\n[plugin_data]\nkey = "未知表"\n'
    data,syntax = parse(text)
    data['orders'][0]['name'] = '改名'
    output = serialize(data,syntax)
    assert '# 文档注释' in output and '# 保留行内注释' in output
    loaded,_ = parse(output)
    assert loaded['plugin_data']['key'] == '未知表'
    assert loaded['metadata']['extension'] == '扩展'
    assert loaded == data


@pytest.mark.parametrize('fault',['replace','fsync','verification'])
def test_atomic_failure_preserves_file_and_state(tmp_path,monkeypatch,fault):
    import app.storage.toml_store as storage
    path = tmp_path/'正式.toml'; store = Store(); data = store.save(sample(),path)
    before,signature,syntax = path.read_bytes(),store.signature,store.syntax
    data['orders'][0]['name'] = '尚未保存'
    edited = deepcopy(data)
    def fail(*args,**kwargs): raise OSError('模拟磁盘错误')
    if fault == 'verification': monkeypatch.setattr(storage,'read',fail)
    else: monkeypatch.setattr(storage.os,fault,fail)
    with pytest.raises(OSError): store.save(data)
    assert path.read_bytes() == before and data == edited
    assert store.signature == signature and store.syntax == syntax
    assert not list(tmp_path.glob('.order-flow-*.tmp'))


@pytest.mark.parametrize('external',['edit','delete','replace'])
def test_external_change_conflict(tmp_path,external):
    path = tmp_path/'文档.toml'; store = Store(); data = store.save(sample(),path)
    if external == 'delete': path.unlink()
    elif external == 'edit': path.write_text('# 外部\n'+path.read_text(encoding='utf-8'),encoding='utf-8')
    else: path.write_text('unrelated = true',encoding='utf-8')
    before = path.read_bytes() if path.exists() else None
    with pytest.raises(ConflictError): store.save(data)
    assert (path.read_bytes() if path.exists() else None) == before
    if external == 'replace':
        with pytest.raises(DocumentError): store.save(data,force=True)
        assert path.read_bytes() == before
    else:
        assert store.save(data,force=True)['orders'] == data['orders']


def test_invalid_toml_and_generic_rejected():
    for text in ['x = [','title="普通 TOML"','[metadata]\nformat="order-flow"\nformat_version=999']:
        with pytest.raises(DocumentError): parse(text)


def test_backup_retention_and_recovery(tmp_path):
    config = Config(tmp_path/'config'); config.values['backup_count'] = 2
    safety = Safety(config); store = Store(); path = tmp_path/'文档.toml'
    data = store.save(sample(),path)
    manual = config.root/'手动保留.toml'; manual.write_text('manual',encoding='utf-8')
    for index in range(4):
        data['orders'][0]['name'] = str(index)
        data = store.save(data,backup=safety.backup)
    assert len(list(config.root.rglob('*.ofbak'))) == 2
    assert manual.read_text(encoding='utf-8') == 'manual'
    data['notes'][0]['content'] = '未保存的便签'
    rec = safety.write_recovery(data,store)
    recovered,syntax,payload = safety.read_recovery(rec)
    assert recovered == data and payload['signature'] == store.signature
    assert read(path)[0]['notes'][0]['content'] == ''
    safety.clear(data['metadata']['document_id']); assert not rec.exists()


def test_config_corruption_and_geometry(tmp_path):
    root = tmp_path/'cfg'; c = Config(root)
    c.values.update(theme='深色',geometry='abc',sizes=[220,600,200]); c.save()
    d = Config(root); assert d.get('theme') == '深色' and d.values['geometry'] == 'abc'
    d.path.write_text('{broken',encoding='utf-8')
    e = Config(root); assert e.warning and e.get('theme') == '海洋蓝'


def test_timer_pause_monotonic_fraction():
    from app.services.timer import SessionClock, duration
    now = [0.0]; clock = SessionClock(lambda:now[0])
    assert clock.tick(True) == 0
    now[0] += 1.6; assert clock.tick(False) == 1
    now[0] += 100; assert clock.tick(True) == 0
    now[0] += .6; assert clock.tick(True) == 1
    assert duration(90061) == '1d 1h 1m 1s'


def test_manual_backup_inside_managed_folder_is_not_pruned(tmp_path):
    config = Config(tmp_path/'cfg'); config.values['backup_count'] = 1
    safety = Safety(config); store = Store(); data = store.save(sample(),tmp_path/'doc.toml')
    safety.backup(store.path)
    folder = next((config.root/'OrderFlow-managed-backups').iterdir())
    manual = folder/'用户手工备份.ofbak'; manual.write_text('do not delete',encoding='utf-8')
    for _ in range(3): safety.backup(store.path)
    assert manual.read_text(encoding='utf-8') == 'do not delete'
    assert len(list(folder.glob('*.ofbak'))) == 2


def test_preserve_repeated_mixed_whitespace_edit():
    from app.services.plain_text import preserve_edit,display_map
    raw = ('a\r\n\u00a0a\ra\u2028a\u2029')*500
    display,_ = display_map(raw)
    assert preserve_edit(raw,'新'+display) == '新'+raw
    assert preserve_edit(raw,display+'尾') == raw+'尾'


@pytest.mark.parametrize('text',['title = "普通 TOML"','[metadata]\nformat="order-flow"\nformat_version=2'])
def test_save_as_never_overwrites_unrelated_or_future_toml(tmp_path,text):
    target = tmp_path/'不得覆盖.toml'; target.write_text(text,encoding='utf-8')
    store = Store()
    with pytest.raises(DocumentError): store.save(sample(),target,save_as=True)
    assert target.read_text(encoding='utf-8') == text and store.path is None
