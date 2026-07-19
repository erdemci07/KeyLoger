from __future__ import annotations
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
import json
import os
import tempfile

EXPORT_VERSION = "1.0"


@dataclass(frozen=True)
class ExportArtifact:
    kind: str
    path: str
    checksum: str | None = None


@dataclass(frozen=True)
class ExportManifest:
    episode_id: str
    profile: str
    status: str = "pending"
    completed_steps: tuple[str, ...] = ()
    artifacts: tuple[ExportArtifact, ...] = ()
    fingerprint: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def atomic_write_json(path: str | Path, data: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", text=True)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def load_json(
    path: str | Path, default: dict[str, Any] | None = None
) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {} if default is None else default
    return json.loads(p.read_text(encoding="utf-8"))
