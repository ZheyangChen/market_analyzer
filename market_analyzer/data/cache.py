from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JsonCache:
    """Simple file cache for raw provider payloads."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def read(self, key: str) -> dict[str, Any] | None:
        path = self._path_for(key)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def write(self, key: str, payload: dict[str, Any]) -> None:
        self._path_for(key).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _path_for(self, key: str) -> Path:
        safe_key = key.replace("/", "_").replace(" ", "_")
        return self.root / f"{safe_key}.json"
