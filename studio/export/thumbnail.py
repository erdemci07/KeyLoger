from __future__ import annotations
from pathlib import Path


class ThumbnailEngine:
    def generate_episode_thumbnail(
        self, out_dir: str | Path, title: str = "Episode", template: dict | None = None
    ) -> str:
        p = Path(out_dir) / "thumbnail.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(("mock-png:" + title).encode())
        return str(p)

    def generate_scene_thumbnail(
        self, out_dir: str | Path, scene_number: int, title: str = "Scene"
    ) -> str:
        p = Path(out_dir) / f"scene_{scene_number:03d}_thumbnail.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(("mock-png:" + title).encode())
        return str(p)
