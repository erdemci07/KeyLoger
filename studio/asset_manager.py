"""Asset discovery and path management for animation production."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True, slots=True)
class AssetRef:
    """Reference to an asset on disk."""

    name: str
    path: Path
    kind: str


class AssetManager:
    """Centralizes asset lookups without changing existing file formats."""

    def __init__(self, asset_dir: Path) -> None:
        self.asset_dir = asset_dir

    def ensure_ready(self) -> None:
        self.asset_dir.mkdir(parents=True, exist_ok=True)

    def resolve(self, *parts: str) -> Path:
        return self.asset_dir.joinpath(*parts)

    def list_assets(self, kind: str | None = None) -> list[AssetRef]:
        if not self.asset_dir.exists():
            return []
        paths: Iterable[Path] = (
            path for path in self.asset_dir.iterdir() if path.is_file()
        )
        assets = [
            AssetRef(name=path.stem, path=path, kind=path.suffix.lstrip(".").lower())
            for path in paths
        ]
        if kind is None:
            return assets
        normalized = kind.lower().lstrip(".")
        return [asset for asset in assets if asset.kind == normalized]

    def output_path(self, output_dir: Path, filename: str) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir / filename
