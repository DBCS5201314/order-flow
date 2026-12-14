"""Explicit UI bindings: document names, user text and stored keys are never translated."""
import json
from pathlib import Path
import re
import sys
from PySide6.QtCore import QObject, QTranslator, QLibraryInfo, QLocale
from PySide6.QtWidgets import QApplication, QComboBox, QTabWidget

_RESOURCE_ROOT = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))
EN = json.loads((_RESOURCE_ROOT/'assets/translations/en.json').read_text(encoding='utf-8'))
REVERSE = {value:key for key,value in EN.items()}
PATTERNS = []
for source,target in EN.items():
    fields = re.findall(r'\{(v\d+)\}',source)
    if fields:
        pattern = re.escape(source)
        for field in fields:
            pattern = pattern.replace(re.escape('{'+field+'}'),f'(?P<{field}>.*?)')
        PATTERNS.append((re.compile('^'+pattern+'$',re.DOTALL),target))


def language():
    app = QApplication.instance()
    return (app.property('orderflow_language') or 'en') if app else 'en'


def tr(source,**values):
    text = str(source)
    if language() == 'en':
        target = EN.get(text)
        if target is None:
            for pattern,translated in PATTERNS:
                match = pattern.fullmatch(text)
                if match:
                    return translated.format(**{k:tr(v) for k,v in match.groupdict().items()})
            target = text
    else:
        target = text
    if values:
        return target.format(**{key:tr(str(value)) if isinstance(value,Exception) else value for key,value in values.items()})
    return target


def set_language(value):
    if value not in ('zh_CN','en'):
        value = 'en'
    app = QApplication.instance()
    if app is None:
        return
    app.setProperty('orderflow_language',value)
    previous = getattr(app,'_orderflow_qt_translator',None)
    if previous:
        app.removeTranslator(previous)
    translator = QTranslator(app)
    if value == 'zh_CN' and translator.load('qtbase_zh_CN',QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    app._orderflow_qt_translator = translator
    QLocale.setDefault(QLocale('zh_CN' if value == 'zh_CN' else 'en_US'))


def bind(obj,property_name,source):
    source = REVERSE.get(source,source) if source not in EN else source
    bindings = getattr(obj,'_i18n_bindings',{})
    bindings[property_name] = source
    obj._i18n_bindings = bindings
    getattr(obj,'set'+property_name[0].upper()+property_name[1:])(tr(source))
    return obj


def retranslate(root):
    for obj in [root,*root.findChildren(QObject)]:
        for prop,source in getattr(obj,'_i18n_bindings',{}).items():
            getattr(obj,'set'+prop[0].upper()+prop[1:])(tr(source))
        if isinstance(obj,QTabWidget):
            for index,source in enumerate(getattr(obj,'_i18n_tabs',[])):
                obj.setTabText(index,tr(source))
        if isinstance(obj,QComboBox) and hasattr(obj,'_i18n_choices'):
            was_blocked = obj.blockSignals(True)
            for index,(source,data) in enumerate(obj._i18n_choices):
                obj.setItemText(index,tr(source))
            obj.blockSignals(was_blocked)
