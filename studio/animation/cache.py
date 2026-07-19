from __future__ import annotations
from pathlib import Path
from threading import RLock
from typing import Any
import hashlib
import json
import shutil
import os
import tempfile


class AnimationCache:
    def __init__(
        self,
        cache_directory: str | Path = "runtime/animation_cache",
        max_size_bytes: int | None = None,
    ):
        self.cache_directory = Path(cache_directory)
        self.cache_directory.mkdir(parents=True, exist_ok=True)
        self.max_size_bytes = max_size_bytes
        self._lock = RLock()
        self.hits = 0
        self.misses = 0

    def key(self, payload: dict[str, Any]) -> str:
        return hashlib.sha256(
            json.dumps(
                payload, sort_keys=True, default=str, separators=(",", ":")
            ).encode()
        ).hexdigest()

    def media_identity(self, path: str | Path | None):
        if not path:
            return None
        p = Path(path)
        if not p.exists():
            return {"path": str(p), "missing": True}
        h = hashlib.sha256()
        h.update(str(p.resolve()).encode())
        h.update(str(p.stat().st_size).encode())
        h.update(str(int(p.stat().st_mtime_ns)).encode())
        return {
            "path": str(p.resolve()),
            "size": p.stat().st_size,
            "mtime_ns": p.stat().st_mtime_ns,
            "sha_hint": h.hexdigest(),
        }

    def get(self, key: str) -> Path | None:
        with self._lock:
            meta = self.cache_directory / key / "metadata.json"
            try:
                data = json.loads(meta.read_text())
            except Exception:
                self.misses += 1
                return None
            out = Path(data.get("output_path", ""))
            if out.exists():
                self.hits += 1
                return out
            self.misses += 1
            return None

    def put(self, key: str, output_path: str | Path, metadata: dict[str, Any]) -> None:
        with self._lock:
            d = self.cache_directory / key
            d.mkdir(parents=True, exist_ok=True)
            out = Path(output_path)
            stored = d / out.name
            if out.exists() and out.resolve() != stored.resolve():
                shutil.copyfile(out, stored)
            data = {**metadata, "output_path": str(stored)}
            fd, tmp = tempfile.mkstemp(dir=d, prefix="metadata", suffix=".tmp")
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, sort_keys=True, indent=2)
            os.replace(tmp, d / "metadata.json")

    def stats(self):
        return {"hits": self.hits, "misses": self.misses}

    def clear(self, key: str | None = None):
        with self._lock:
            if key:
                shutil.rmtree(self.cache_directory / key, ignore_errors=True)
            else:
                for p in self.cache_directory.iterdir():
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
