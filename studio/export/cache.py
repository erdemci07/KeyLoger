from __future__ import annotations
from pathlib import Path
from threading import RLock
from typing import Any
import hashlib
import json
from .manifest import atomic_write_json, load_json


class ExportCache:
    def __init__(self, cache_dir: str | Path = "runtime/export_cache") -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()

    def fingerprint(self, payload: dict[str, Any]) -> str:
        raw = json.dumps(
            payload, sort_keys=True, default=str, separators=(",", ":")
        ).encode()
        return hashlib.sha256(raw).hexdigest()

    def path(self, episode_id: str, profile: str) -> Path:
        return self.cache_dir / episode_id / f"{profile}.json"

    def get(
        self, episode_id: str, profile: str, fingerprint: str
    ) -> dict[str, Any] | None:
        with self._lock:
            data = load_json(self.path(episode_id, profile), {})
            return data if data.get("fingerprint") == fingerprint else None

    def set(self, episode_id: str, profile: str, data: dict[str, Any]) -> None:
        with self._lock:
            atomic_write_json(self.path(episode_id, profile), data)

    def clear(self, episode_id: str | None = None) -> None:
        import shutil

        with self._lock:
            target = self.cache_dir / episode_id if episode_id else self.cache_dir
            if target.exists():
                shutil.rmtree(target)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
