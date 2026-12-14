"""Real specification-sized workload, not a timing assertion tied to one machine."""
import json
from pathlib import Path
import platform
import sys
import tempfile
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from app.models.document import blank,uid,validate
from app.storage.toml_store import Store
from app.services.config import Config
from app.views.main_window import MainWindow

app = QApplication.instance() or QApplication([])
data = blank()
for i in range(1000):
    item = dict(id=uid(),name=f'条例 {i}',expanded=True)
    if 0 < i < 20: item['parent_id'] = data['orders'][i-1]['id']
    data['orders'].append(item)
for i in range(5000):
    data['text_blocks'].append(dict(id=uid(),name=f'文本 {i}',expanded=True,
        order_id=data['orders'][i%1000]['id'],content='长正文\n'*25000 if i == 0 else '正文 中文 😀'))
for i in range(100):
    data['notes'].append(dict(id=uid(),name=f'便签 {i}',content='独立记录',expanded=False))
result = dict(platform=platform.platform(),python=sys.version.split()[0],orders=1000,text_blocks=5000,
              notes=100,depth=20,long_text_chars=len(data['text_blocks'][0]['content']))
def timed(label,action):
    start=perf_counter(); value=action(); result[label]=round(perf_counter()-start,4); return value
with tempfile.TemporaryDirectory(prefix='orderflow-benchmark-') as tmp:
    timed('validate_seconds',lambda:validate(data))
    store=Store()
    saved=timed('atomic_save_seconds',lambda:store.save(data,Path(tmp)/'性能.toml'))
    result['file_bytes']=store.path.stat().st_size
    loaded=timed('open_parse_validate_seconds',lambda:Store().open(store.path))
    assert saved == loaded
    window=MainWindow(Config(Path(tmp)/'config'),False)
    def render():
        window.controller.load(loaded); window.render(); window.show(); app.processEvents()
    timed('window_load_render_seconds',render)
    ident = data['text_blocks'][0]['id']
    def typing():
        for i in range(100):
            window.controller.update('text_blocks',ident,'content',data['text_blocks'][0]['content']+str(i))
    timed('model_100_text_updates_seconds',typing)
    # UI edit itself: use the currently visible 100,000-character editor.
    def editor_typing():
        editor=window.panes['text_blocks'].cards[ident].editor
        editor.moveCursor(__import__('PySide6.QtGui',fromlist=['QTextCursor']).QTextCursor.End)
        for i in range(100): editor.insertPlainText('字')
        app.processEvents()
    timed('gui_100_chars_seconds',editor_typing)
    window.controller.saved=__import__('copy').deepcopy(window.controller.data)
    window.close()
output=Path(__file__).resolve().parents[1]/'reports/performance.json'
output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
