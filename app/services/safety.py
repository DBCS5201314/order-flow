from datetime import datetime
from pathlib import Path
import json
import os
import shutil
from uuid import uuid4
from app.storage.toml_store import serialize, parse


class Safety:
    def __init__(self, config):
        self.config = config
        self.root = config.root
        self.recovery_dir = self.root / 'recovery'
        self.recovery_dir.mkdir(exist_ok=True)

    def backup(self, path):
        if not self.config.get('backup'):
            return
        base = Path(self.config.get('backup_dir') or self.root) / 'OrderFlow-managed-backups'
        # Per-source directory avoids pruning another document's backups.
        import hashlib
        folder = base / hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:20]
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{path.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}-{uuid4().hex[:6]}.ofbak"
        shutil.copy2(path, folder / name)
        registry = folder / '.order-flow-backups.json'
        try:
            entries = json.loads(registry.read_text(encoding='utf-8')) if registry.exists() else []
            if not isinstance(entries,list): entries = []
            entries = [entry for entry in entries if isinstance(entry,str) and Path(entry).name == entry and entry.endswith('.ofbak')]
        except (ValueError,OSError):
            # A damaged registry must never turn unknown files into deletion targets.
            entries = []
        entries.append(name)
        keep = self.config.get('backup_count')
        obsolete = entries[:-keep]
        temp = registry.with_suffix('.tmp')
        temp.write_text(json.dumps(entries[-keep:],ensure_ascii=False),encoding='utf-8')
        os.replace(temp,registry)
        for entry in obsolete:
            (folder/entry).unlink(missing_ok=True)

    def write_recovery(self, data, store, key=None):
        ident = key or data["metadata"]["document_id"]
        if Path(ident).name != ident:
            raise ValueError("Invalid recovery key")
        path = self.recovery_dir / f"{ident}.json"
        temp = path.with_suffix('.tmp')
        payload = dict(toml=serialize(data, store.syntax), path=str(store.path) if store.path else None,
                       signature=store.signature, recovered_at=datetime.now().astimezone().isoformat())
        with temp.open('w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
        return path

    def candidates(self):
        return sorted(self.recovery_dir.glob('*.json'))

    def read_recovery(self, path):
        payload = json.loads(path.read_text(encoding='utf-8'))
        data, syntax = parse(payload['toml'])
        return data, syntax, payload

    def clear(self, ident):
        (self.recovery_dir / f'{ident}.json').unlink(missing_ok=True)
