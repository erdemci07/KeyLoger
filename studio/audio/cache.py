from __future__ import annotations
from pathlib import Path
from threading import RLock
from typing import Any
import hashlib
import json
import os
import shutil
import tempfile
import time
from .models import AudioRequest, AudioResult


class AudioCache:
    def __init__(
        self,
        directory: str | Path = "runtime/audio_cache",
        max_size_bytes: int | None = None,
    ):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.max_size_bytes = max_size_bytes
        self._lock = RLock()
        self.hits = 0
        self.misses = 0
        self.corruptions = 0

    def key_for(
        self,
        provider: str,
        request: AudioRequest,
        provider_config: dict[str, Any] | None = None,
    ) -> str:
        ref = None
        if request.reference_audio_path:
            p = Path(request.reference_audio_path)
            ref = {
                "path": str(p),
                "size": p.stat().st_size if p.exists() else None,
                "mtime": p.stat().st_mtime if p.exists() else None,
            }
        payload = {
            "provider": provider,
            "text": request.text,
            "speaker": request.speaker,
            "voice": request.voice,
            "emotion": request.emotion,
            "language": request.language,
            "speed": request.speed,
            "pitch": request.pitch,
            "sample_rate": request.sample_rate,
            "reference": ref,
            "provider_config": provider_config or request.provider_config,
        }
        return hashlib.sha256(
            json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        ).hexdigest()

    def paths(self, key):
        d = self.directory / key[:2] / key
        return d, d / "metadata.json", d / "clip.wav"

    def get(self, key) -> AudioResult | None:
        with self._lock:
            d, m, c = self.paths(key)
            if not m.exists() or not c.exists():
                self.misses += 1
                return None
            try:
                data = json.loads(m.read_text(encoding="utf-8"))
                res = AudioResult.from_dict(data["result"])
                os.utime(m, None)
                self.hits += 1
                return res
            except Exception:
                self.corruptions += 1
                shutil.rmtree(d, ignore_errors=True)
                self.misses += 1
                return None

    def put(self, key, result: AudioResult, source_path: str | Path) -> AudioResult:
        with self._lock:
            d, m, c = self.paths(key)
            d.mkdir(parents=True, exist_ok=True)
            if Path(source_path).resolve() != c.resolve():
                shutil.copy2(source_path, c)
            clip = result.clip
            if clip:
                clip = type(clip)(**{**clip.to_dict(), "path": str(c)})
            stored = AudioResult(
                result.request,
                clip,
                False,
                result.warnings,
                result.provider,
                result.metadata,
            )
            payload = json.dumps(
                {"key": key, "created": time.time(), "result": stored.to_dict()},
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            fd, tmp = tempfile.mkstemp(dir=d, prefix="metadata", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp, m)
            self.cleanup()
            return stored

    def clear(self, key: str | None = None):
        with self._lock:
            if key is None:
                shutil.rmtree(self.directory, ignore_errors=True)
                self.directory.mkdir(parents=True, exist_ok=True)
            else:
                shutil.rmtree(self.paths(key)[0], ignore_errors=True)

    def stats(self):
        return {
            "hits": self.hits,
            "misses": self.misses,
            "corruptions": self.corruptions,
        }

    def cleanup(self):
        if not self.max_size_bytes:
            return
        entries = []
        total = 0
        for p in self.directory.rglob("*"):
            if p.is_file():
                s = p.stat().st_size
                total += s
                entries.append((p.stat().st_mtime, s, p))
        for _, s, p in sorted(entries):
            if total <= self.max_size_bytes:
                break
            root = p.parent
            shutil.rmtree(root, ignore_errors=True)
            total -= s
