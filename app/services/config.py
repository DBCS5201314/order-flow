from pathlib import Path
from copy import deepcopy
import json
import os
from PySide6.QtCore import QStandardPaths

DEFAULTS = dict(tutorial_seen=False, language='en', theme='海洋蓝', custom={}, ui_font='Microsoft YaHei UI', title_font='Microsoft YaHei UI',
                body_font='Microsoft YaHei UI', ui_size=12, title_size=13, body_size=12,
                spacing=10, header_height=42, show_orders=True, show_notes=True,
                sizes=[384,640,256], wrap=True, expanded=True,
                order_name='新建条例', text_name='新建文本', note_name='新建便签',
                confirm_empty=False, confirm_delete=True, autosave=False, autosave_minutes=5,
                backup=True, backup_dir='', backup_count=10, recovery=True, recovery_seconds=30,
                desktop_shortcut=True, close_to_tray=True, tray_choice_seen=False, reopen_tabs=True, last_tabs=[], last_active_tab=0, recent=[])


class Config:
    def __init__(self, root=None):
        self.root = Path(root or QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'settings.json'
        self.values = deepcopy(DEFAULTS)
        self.warning = None
        try:
            if self.path.exists():
                saved = json.loads(self.path.read_text(encoding='utf-8'))
                for key, default in DEFAULTS.items():
                    if key in saved and type(saved[key]) is type(default):
                        self.values[key] = saved[key]
                if isinstance(saved.get("geometry"),str):
                    self.values["geometry"] = saved["geometry"]
        except (OSError, ValueError, TypeError, AttributeError):
            self.warning = '本地设置损坏，已使用默认设置；原设置文件保留。'
        self.sanitize()

    def sanitize(self):
        # Text always wraps; horizontal scrolling is no longer an editing mode.
        self.values['wrap'] = True
        if self.values["language"] not in ("zh_CN","en"):
            self.values["language"] = DEFAULTS["language"]
        for key, low, high in [('ui_size',8,32),('title_size',8,36),('body_size',8,40),
                              ('spacing',0,24),('header_height',28,72),('autosave_minutes',1,120),
                              ('backup_count',1,100),('recovery_seconds',10,600)]:
            self.values[key] = max(low, min(high, self.values[key]))
        if len(self.values['sizes']) != 3 or any(type(x) is not int or x < 0 for x in self.values['sizes']):
            self.values['sizes'] = [384,640,256]
        self.values['recent'] = [s for s in self.values['recent'] if isinstance(s,str)][:12]
        tabs = []
        for entry in self.values['last_tabs'][:1000]:
            if not isinstance(entry,dict):
                continue
            kind = entry.get('kind')
            if kind == 'file' and isinstance(entry.get('path'),str) and entry['path'] and '\x00' not in entry['path'] and len(entry['path']) <= 32768:
                clean = dict(kind='file',path=entry['path'])
            elif kind == 'tutorial' and entry.get('language') in ('en','zh_CN'):
                clean = dict(kind='tutorial',language=entry['language'])
            elif kind == 'blank':
                clean = dict(kind='blank')
            else:
                continue
            selected = entry.get('selected')
            if isinstance(selected,str) and len(selected)==36:
                clean['selected'] = selected
            tabs.append(clean)
        self.values['last_tabs'] = tabs
        active = self.values['last_active_tab']
        self.values['last_active_tab'] = max(0,min(active,len(tabs)-1)) if type(active) is int and tabs else 0
        for key in ('order_name','text_name','note_name'):
            if not self.values[key].strip():
                self.values[key] = DEFAULTS[key]

    def save(self):
        self.sanitize()
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.values, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temp, self.path)

    def get(self, key):
        return self.values[key]

    def recent(self, path):
        self.values['recent'] = [str(path)] + [p for p in self.get('recent') if p != str(path)]
        self.values['recent'] = self.values['recent'][:12]
        self.save()
