import os
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('XDG_CACHE_HOME','/tmp/orderflow-test-cache')


@pytest.fixture(autouse=True)
def isolated_document_suggestions(monkeypatch,tmp_path):
    # Save dialog tests must not create directories in the real user's Documents.
    from app.services import file_locations
    monkeypatch.setattr(file_locations,'documents_location',lambda:tmp_path/'Documents')
