"""JSON persistence layer for long-term memory."""

from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class MemoryStore:
    """Thread-safe JSON store with mtime-aware episode caching."""

    def __init__(
        self, root: str | Path = "memory", backup_root: str | Path = "memory_backup"
    ) -> None:
        self.root = Path(root)
        self.backup_root = Path(backup_root)
        self.episodes_dir = self.root / "episodes"
        self.global_dir = self.root / "global"
        self.statistics_dir = self.root / "statistics"
        self._lock = threading.RLock()
        self._cache: Dict[str, Tuple[int, int, Dict[str, Any]]] = {}
        self.ensure_dirs()

    def ensure_dirs(self) -> None:
        for directory in (self.episodes_dir, self.global_dir, self.statistics_dir):
            directory.mkdir(parents=True, exist_ok=True)

    def episode_path(self, episode_id: str) -> Path:
        return self.episodes_dir / f"{episode_id}.json"

    def write_json(self, path: Path, data: Dict[str, Any]) -> None:
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
            tmp.replace(path)

    def read_json(self, path: Path) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not path.exists():
                return None
            return json.loads(path.read_text(encoding="utf-8"))

    def save_episode(self, episode_id: str, data: Dict[str, Any]) -> None:
        path = self.episode_path(episode_id)
        self.write_json(path, data)
        with self._lock:
            self._cache[episode_id] = (
                path.stat().st_mtime_ns,
                path.stat().st_size,
                data,
            )

    def load_episode(self, episode_id: str) -> Optional[Dict[str, Any]]:
        path = self.episode_path(episode_id)
        with self._lock:
            if not path.exists():
                self._cache.pop(episode_id, None)
                return None
            stat = path.stat()
            mtime = stat.st_mtime_ns
            size = stat.st_size
            cached = self._cache.get(episode_id)
            if cached and cached[0] == mtime and cached[1] == size:
                return dict(cached[2])
            data = self.read_json(path)
            if data is not None:
                self._cache[episode_id] = (mtime, size, data)
            return dict(data) if data is not None else None

    def episode_exists(self, episode_id: str) -> bool:
        return self.episode_path(episode_id).exists()

    def list_episode_ids(self) -> List[str]:
        return sorted(path.stem for path in self.episodes_dir.glob("*.json"))

    def backup(self) -> Path:
        with self._lock:
            self.backup_root.mkdir(parents=True, exist_ok=True)
            target = self.backup_root / "latest"
            if target.exists():
                shutil.rmtree(target)
            if self.root.exists():
                shutil.copytree(self.root, target)
            else:
                target.mkdir(parents=True)
            return target

    def restore(self, source: str | Path | None = None) -> None:
        with self._lock:
            src = Path(source) if source else self.backup_root / "latest"
            if not src.exists():
                raise FileNotFoundError(f"Backup not found: {src}")
            if self.root.exists():
                shutil.rmtree(self.root)
            shutil.copytree(src, self.root)
            self.ensure_dirs()
            self._cache.clear()
