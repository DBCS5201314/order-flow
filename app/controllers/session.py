"""Per-tab state, kept independent from the shared three-pane view."""
from dataclasses import dataclass, field
from time import monotonic
from uuid import uuid4
from app.controllers.document import Controller
from app.storage.toml_store import Store
from app.services.timer import SessionClock


@dataclass(eq=False)
class DocumentSession:
    controller: Controller = field(default_factory=Controller)
    store: Store = field(default_factory=Store)
    clock: SessionClock = field(default_factory=SessionClock)
    tutorial_document: bool = False
    tutorial_language: str | None = None
    keep_empty: bool = False
    document_label: str | None = None
    editor_states: dict = field(default_factory=dict)
    selected_card: tuple = ('orders',None)
    marked: set = field(default_factory=set)
    anchor: str | None = None
    last_autosave: float = field(default_factory=monotonic)
    last_recovery: float = field(default_factory=monotonic)
    recovery_error: bool = False
    scrolls: dict = field(default_factory=dict)
    recovery_key: str = field(default_factory=lambda:'session-'+uuid4().hex)
    closed: bool = False
    network_role: str | None = None
    network_allow_export: bool = False
    network_seconds: int = 0
