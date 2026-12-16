from copy import deepcopy
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog
from app.models.document import blank,uid
from app.services.config import Config
from app.services.i18n import set_language
from app.storage.markdown_export import render_markdown,write_markdown
from app.storage.toml_store import Store
from app.views.main_window import MainWindow


def example():
    data=blank(); data['metadata']['name']='写作计划'
    root,child,other=uid(),uid(),uid()
    data['orders']=[dict(id=child,parent_id=root,name='子条例',expanded=False),
                    dict(id=root,name='第一章',expanded=False,color='#FFAA00'),
                    dict(id=other,name='第二章',expanded=True)]
    data['text_blocks']=[dict(id=uid(),order_id=child,name='段落',content='子条例正文',expanded=False),
        dict(id=uid(),order_id=root,name='重点',content='中文 😀\n\t  保留空格\n```python\nprint(1)\n```',expanded=False)]
    data['notes']=[dict(id=uid(),name='提醒',content='明天继续',expanded=False)]
    return data


def test_export_contains_full_ordered_hierarchy_and_hidden_content_without_internal_fields():
    data=example(); before=deepcopy(data); result=render_markdown(data)
    assert result.startswith('# 写作计划\n\n## 第一章\n\n**重点**')
    assert result.index('重点')<result.index('### 子条例')<result.index('## 第二章')<result.index('## 便签')
    assert data['text_blocks'][1]['content'] in result
    assert '子条例正文' in result and '### 提醒\n\n明天继续' in result
    for key in ['metadata','document_id','parent_id','order_id','expanded','created_at','#FFAA00',data['metadata']['document_id']]:
        assert key not in result
    assert data==before


def test_export_preserves_deep_hierarchy_with_valid_markdown_headings_and_literal_titles():
    data=blank(); parent=None
    for index in range(12):
        item=dict(id=uid(),name='章节 *星号* [方括号]\n续行',expanded=True)
        if parent:item['parent_id']=parent
        parent=item['id']; data['orders'].append(item)
    result=render_markdown(data)
    assert '###### 章节 \\*星号\\* \\[方括号\\] 续行 <!-- order-flow-depth: 12 -->' in result
    assert all(not line.startswith('#######') for line in result.splitlines())
    assert render_markdown(blank())=='# 未命名\n'


@pytest.mark.parametrize('stage',['fsync','replace'])
def test_atomic_export_failure_preserves_existing_file_and_removes_temp(tmp_path,monkeypatch,stage):
    import app.storage.markdown_export as module
    path=tmp_path/'导出.md'; path.write_bytes(b'original')
    def fail(*args):raise OSError('disk failed')
    monkeypatch.setattr(module.os,stage,fail)
    with pytest.raises(OSError):write_markdown(path,'新的内容')
    assert path.read_bytes()==b'original'
    assert list(tmp_path.iterdir())==[path]


def test_export_utf8_preserves_body_bytes(tmp_path):
    data=example(); path=tmp_path/'中文.md'; text=render_markdown(data)
    write_markdown(path,text)
    assert path.read_bytes()==text.encode('utf-8')


@pytest.fixture
def window(qtbot,tmp_path):
    config=Config(tmp_path/'cfg'); config.values['language']='zh_CN'
    w=MainWindow(config,False)
    def clean(obj):
        for session in obj.sessions:session.controller.saved=deepcopy(session.controller.data)
    qtbot.addWidget(w,before_close_func=clean)
    w.show(); qtbot.wait(20)
    yield w
    clean(w);w.close();set_language('zh_CN')


def test_menu_export_current_unsaved_tab_commits_name_and_retains_dirty_history(window,qtbot,tmp_path,monkeypatch):
    w=window; w.controller.load(example()); w.new()
    current=w.controller; ident=current.add('notes',name='待改名');qtbot.wait(30)
    card=w.panes['notes'].cards[ident]; card.rename();card.name_edit.setText('已提交名称')
    path=tmp_path/'AI阅读'; monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    before_id=current.data['metadata']['document_id']; store=w.store
    assert w.export_markdown()
    result=path.with_suffix('.md').read_text(encoding='utf-8')
    assert '已提交名称' in result and '第一章' not in result
    assert current.dirty and w.store is store and w.store.path is None
    assert current.history.index>0 and current.data['metadata']['document_id']==before_id
    action=next(a for a in w.actions() if a.text()=='导出当前项目')
    assert action.shortcut().toString()=='Ctrl+Shift+E'


def test_export_saved_source_unchanged_cancel_and_error_keep_state(window,tmp_path,monkeypatch):
    w=window; source=tmp_path/'源文件.ofd'
    w.store.save(example(),source); w.controller.load(w.store.open(source))
    original=source.read_bytes(); before=deepcopy(w.controller.data); history=w.controller.history.index
    path=tmp_path/'阅读.MD'; monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert w.export_markdown() and path.is_file()
    # Compare directory entry names, not case-variant path existence: Windows
    # normally treats .MD and .md as the same file. Also catch duplicate suffixes.
    assert {item.name for item in tmp_path.iterdir() if item.is_file()}=={source.name,path.name}
    assert path.read_text(encoding='utf-8').startswith('# 源文件\n')
    assert not w.controller.dirty and source.read_bytes()==original
    assert w.controller.history.index==history and w.store.path==source
    assert w.controller.data['orders']==before['orders']
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:('',''))
    assert not w.export_markdown() and not w.controller.dirty
    messages=[];monkeypatch.setattr(w,'error',messages.append)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(tmp_path/'missing'/'x.md'),''))
    assert not w.export_markdown() and messages and source.read_bytes()==original


def test_export_cannot_overwrite_open_project_before_appending_suffix(window,tmp_path,monkeypatch):
    w=window; path=tmp_path/'源文件.ofd'; Store().save(example(),path);w.open_path(path)
    before=path.read_bytes();w.new();messages=[]
    monkeypatch.setattr(w,'error',messages.append)
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert not w.export_markdown() and messages and path.read_bytes()==before


def test_export_english_ui_localizes_notes_heading_without_translating_content(window,tmp_path,monkeypatch):
    w=window; w.controller.load(example());w.switch_language('en',persist=False)
    path=tmp_path/'english.md';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
    assert w.export_markdown()
    text=path.read_text(encoding='utf-8')
    assert '## Notes' in text and '第一章' in text and '明天继续' in text
    assert any(a.text()=='Import and export…' for a in w.file_menu.actions())


def test_markdown_roundtrip_preserves_original_numbers_only():
    from app.storage.structured import parse_md,render_profile
    data=example()
    data['orders'][1]['name']='2026 计划'
    data['orders'][0]['name']='1.1 手写编号'
    for render in (render_markdown,render_profile):
        doc=parse_md(render(data))
        assert [o['name'] for o in doc['orders']]==['2026 计划','1.1 手写编号','第二章']
        assert doc['notes'][0]['name']=='提醒'


def test_legacy_numbers_are_opt_in_and_mixed_outlines_are_untouched():
    from app.storage.structured import parse_md
    text='# 1 项目\n## 1 甲\n### 1.1 2026 计划\n**1 卡片**\n1 正文\n## 2 乙\n---\n## Notes\n### 1 提醒'
    assert parse_md(text)['orders'][0]['name']=='1 甲'
    doc=parse_md(text,strip_numbers=True)
    assert [o['name'] for o in doc['orders']]==['甲','2026 计划','乙']
    assert doc['notes'][0]['name']=='提醒'
    assert doc['metadata']['name']=='1 项目'
    assert doc['text_blocks'][0]['name']=='1 卡片'
    assert doc['text_blocks'][0]['content']=='1 正文'
    for mixed in ['乙','02 乙','2026 乙','2.0 乙','2']:
        assert parse_md(text.replace('2 乙',mixed),strip_numbers=True)['orders'][0]['name']=='1 甲'


def test_cleanup_option_only_on_markdown_import(window,monkeypatch,tmp_path):
    from app.views.transfer import Transfer
    dialog=Transfer(window)
    assert not dialog.strip_numbers.isHidden() and not dialog.strip_numbers.isChecked()
    dialog.direction.setCurrentIndex(1)
    assert dialog.strip_numbers.isHidden()
    dialog.direction.setCurrentIndex(0)
    dialog.format.setCurrentIndex(1)
    assert dialog.strip_numbers.isHidden()
    dialog.format.setCurrentIndex(0)
    dialog.strip_numbers.setChecked(True)
    path=tmp_path/'旧.md'
    path.write_text('# 示例\n## 1 甲\n### 1.1 乙',encoding='utf-8')
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(path),''))
    dialog.run()
    assert [o['name'] for o in window.controller.data['orders']]==['甲','乙']


def test_reading_export_deep_outline_import():
    from app.storage.structured import parse_md
    data=blank()
    for i in range(8):
        item=dict(id=uid(),name=f'Level {i}',expanded=True)
        if i:item['parent_id']=data['orders'][-1]['id']
        data['orders'].append(item)
    orders=parse_md(render_markdown(data))['orders']
    assert len(orders)==8
    for i in range(1,8):
        assert orders[i]['name']==f'Level {i}' and orders[i]['parent_id']==orders[i-1]['id']
