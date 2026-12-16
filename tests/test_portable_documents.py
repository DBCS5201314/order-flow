from pathlib import Path
from copy import deepcopy
from zipfile import ZipFile
import base64
import tomllib
import pytest
from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox
from app.storage.toml_store import Store,serialize,read
from app.storage.container import Locked,MAGIC
from app.storage.structured import parse_md,render_profile
from app.storage.config_export import render_config
from app.services.safety import Safety
from app.services.config import Config
from app.views.main_window import MainWindow
from app.views.local_tools import snapshot,Versions,password_dialog,commit_history,compare
from app.views.transfer import exchange_export,exchange_import,add_picture,clean_copy,Transfer

ICON=Path(__file__).resolve().parents[1]/'assets/icons/order-flow.png'


def doc():
    return parse_md('# Test\n## A <!-- red -->\n**Diary**\nCONFIDENTIAL\n\n---\n## Notes\n### N\nsecret')


def test_migrates_old_project_dedup_and_relocation(tmp_path):
    p=tmp_path/'old.ofd'
    p.write_text(serialize(doc()),encoding='utf-8')
    s=Store()
    data=s.open(p)
    s.history=[dict(name='release',note='a',data=deepcopy(data),id=data['metadata']['document_id'],at='2026')]
    s.save(data)
    with ZipFile(p) as z:
        assert 'manifest.json' in z.namelist()
        assert len([n for n in z.namelist() if n.startswith('objects/')])==2
    moved=p.rename(tmp_path/'other.ofd')
    other=Store()
    other.open(moved)
    assert other.history==s.history


def test_encrypted_container_recovery_and_tamper(tmp_path):
    p=tmp_path/'secure.ofd'
    s=Store()
    s.set_password('passphrase')
    d=doc()
    s.history=[dict(id=d['metadata']['document_id'],name='HIDDEN',note='note',at='today',data=d)]
    s.save(d,p)
    raw=p.read_bytes()
    assert raw.startswith(MAGIC) and b'CONFIDENTIAL' not in raw
    for key in (None,'incorrect'):
        with pytest.raises(Locked):Store().open(p,key)
    assert Store().open(p,'passphrase')['notes']==d['notes']
    safety=Safety(Config(tmp_path/'config'))
    rec=safety.write_recovery(d,s)
    assert rec.read_bytes().startswith(MAGIC)
    with pytest.raises(Locked):safety.read_recovery(rec)
    data,_,meta=safety.read_recovery(rec,'passphrase')
    assert data==d and meta['_history']==s.history
    p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
    with pytest.raises(Locked):Store().open(p,'passphrase')


def test_failed_archive_commit_keeps_disk(tmp_path,monkeypatch):
    s=Store()
    p=tmp_path/'p.ofd'
    d=s.save(doc(),p)
    raw=p.read_bytes()
    def fail(*args):raise OSError('full')
    monkeypatch.setattr('app.storage.toml_store.os.replace',fail)
    with pytest.raises(OSError):s.save(d)
    assert raw==p.read_bytes() and not list(tmp_path.glob('*.tmp'))


@pytest.mark.parametrize('fmt',['md','toml'])
def test_images_roundtrip_and_skip(qapp,tmp_path,fmt):
    data=doc()
    b=data['text_blocks'][0]
    b.update(of_image=True,content='data:image/png;base64,'+base64.b64encode(ICON.read_bytes()).decode())
    p=tmp_path/'img.ofd'
    Store().save(data,p)
    assert read(p)[0]['text_blocks'][0]==b
    render=render_profile if fmt=='md' else render_config
    text=render(exchange_export(data,fmt,images=True))
    out=exchange_import(text,fmt,'Imported',notes=False)
    assert out['text_blocks'][0]['content']==b['content']
    assert out['text_blocks'][0]['of_image'] and not out['notes']
    assert not exchange_import(text,fmt,'Imported',images=False)['text_blocks']
    assert 'base64' not in render(exchange_export(data,fmt))


def test_config_root_types_and_tables():
    text='n=1\ncode="001"\n[main]\nrun=true\n[[main.person]]\nname="Li"\nyears=21\n'
    assert tomllib.loads(render_config(exchange_import(text,'toml','config')))==tomllib.loads(text)


@pytest.fixture
def win(qtbot,tmp_path):
    w=MainWindow(Config(tmp_path/'cfg'),False)
    qtbot.addWidget(w,before_close_func=lambda obj:[setattr(s.controller,'saved',deepcopy(s.controller.data)) for s in obj.sessions])
    w.show()
    w.controller.load(w.store.save(doc(),tmp_path/'draft.ofd'))
    qtbot.wait(30)
    return w


def test_snapshot_isolated_and_clean_copy(win,tmp_path,monkeypatch):
    w=win
    w.controller.update('text_blocks',w.controller.data['text_blocks'][0]['id'],'content','New draft')
    snapshot(w,'note','v1')
    disk=Store()
    old=disk.open(w.store.path)
    assert old['text_blocks'][0]['content']=='CONFIDENTIAL'
    assert 'New draft' in compare(old,disk.history[0]['data'])
    assert w.controller.dirty and 'history' not in w.network.export_snapshot()
    p=tmp_path/'clean.ofd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**kw:(str(p),''))
    clean_copy(w)
    copy=Store()
    assert copy.open(p)['text_blocks'][0]['content']=='New draft' and not copy.history
    commit_history(w,[])
    disk.open(w.store.path)
    assert not disk.history


def test_ui_encryption_and_media(win,monkeypatch,qtbot):
    w=win
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**kw:(str(ICON),''))
    add_picture(w)
    qtbot.wait(40)
    photo=w.controller.data['text_blocks'][-1]
    assert not w.panes['text_blocks'].cards[photo['id']].image_button.icon().isNull()
    monkeypatch.setattr(QInputDialog,'getText',lambda *a,**kw:('password123',True))
    monkeypatch.setattr(QMessageBox,'information',lambda *a:None)
    password_dialog(w)
    with pytest.raises(Locked):Store().open(w.store.path)
    assert Store().open(w.store.path,'password123')['text_blocks'][-1]==photo
    snapshot(w,'Encrypted')
    dlg=Versions(w)
    dlg.restore_version()
    assert w.store.secret and w.controller.dirty and not w.store.path


def test_transfer_widget(win,tmp_path,monkeypatch):
    w=win
    p=tmp_path/'demo.toml'
    p.write_text('[server]\nport=123',encoding='utf-8')
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**kw:(str(p),''))
    dialog=Transfer(w,False,'toml')
    dialog.run()
    assert w.controller.dirty and w.controller.data['text_blocks'][0]['content']=='123'


def test_compare_then_save_without_history(win,tmp_path,monkeypatch):
    w=win
    first=w.store.path
    snapshot(w,'first','A')
    w.controller.update('text_blocks',w.controller.data['text_blocks'][0]['id'],'content','second draft')
    snapshot(w,'second','B')
    dlg=Versions(w)
    dlg.history.setCurrentRow(1)
    dlg.compare_target.setCurrentIndex(1)
    assert '+second draft' in dlg.diff.toPlainText()
    path=tmp_path/'no-history.ofd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.No)
    assert w.save(True) and not w.store.history
    original=Store()
    original.open(first)
    assert len(original.history)==2 and original.history[1]['name']=='A'


def test_upgrade_never_overwrites_old_backup(tmp_path):
    p=tmp_path/'draft.ofd'
    raw=serialize(doc()).encode()
    p.write_bytes(raw)
    existing=tmp_path/'draft.v1.ofd'
    existing.write_bytes(b'user data')
    s=Store()
    data=s.open(p)
    assert p.read_bytes()==raw
    data=s.save(data)
    assert existing.read_bytes()==b'user data'
    assert (tmp_path/'draft.v1-2.ofd').read_bytes()==raw
    s.save(data)
    assert not (tmp_path/'draft.v1-3.ofd').exists()


def test_failed_upgrade_aborts_before_replace(tmp_path,monkeypatch):
    p=tmp_path/'old.ofd'
    raw=serialize(doc()).encode()
    p.write_bytes(raw)
    s=Store()
    d=s.open(p)
    def fail(*args):raise OSError('full')
    monkeypatch.setattr('app.storage.toml_store.preserve_legacy',fail)
    with pytest.raises(OSError):s.save(d)
    assert p.read_bytes()==raw


def test_legacy_password_creates_separate_file(win,tmp_path,monkeypatch):
    w=win
    original=tmp_path/'v1.ofd'
    raw=serialize(doc()).encode()
    original.write_bytes(raw)
    assert w.open_path(original)
    target=tmp_path/'v2.ofd'
    monkeypatch.setattr(QInputDialog,'getText',lambda *a,**kw:('password123',True))
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox,'information',lambda *a,**kw:None)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**kw:(str(target),''))
    password_dialog(w)
    assert original.read_bytes()==raw and target.read_bytes().startswith(MAGIC)
    assert Store().open(target,'password123')['orders']==w.controller.data['orders']
