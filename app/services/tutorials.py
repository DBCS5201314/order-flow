"""Immutable bundled lessons are opened as independent, unsaved practice copies."""
from pathlib import Path
import sys
from app.models.document import uid,now
from app.storage.toml_store import read

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))/'assets/tutorials'


def tutorial_path(language):
    return ROOT/('tutorial.en.ofd' if language=='en' else 'tutorial.zh_CN.ofd')


def bundled_tutorial_language(path):
    if path is None:return None
    target=Path(path).resolve()
    for language in ('zh_CN','en'):
        if target==tutorial_path(language).resolve():return language
    return None


def load_tutorial(language):
    data,_=read(tutorial_path(language))
    data['metadata'].update(document_id=uid(),created_at=now(),editing_seconds=0)
    data['metadata'].pop('saved_at',None)
    return data
