from __future__ import annotations
from pathlib import Path
from typing import Any
import json
from datetime import datetime, timezone

PIPELINE_VERSION = "1.0"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class MetadataEngine:
    def generate(
        self,
        episode_id: str,
        title: str,
        scenes: list[Any],
        duration: float,
        provider_info: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        chars = []
        topics = []
        vocab = []
        for s in scenes:
            m = getattr(s, "metadata", {}) or {}
            chars += list(m.get("characters", []))
            topics += list(m.get("topics", []))
            vocab += list(m.get("vocabulary", []))
        return {
            "episode_id": episode_id,
            "title": title,
            "description": (extra or {}).get("description", title),
            "duration": duration,
            "scene_count": len(scenes),
            "characters": sorted(set(chars)),
            "topics": sorted(set(topics)),
            "vocabulary": sorted(set(vocab)),
            "provider_information": provider_info or {},
            "pipeline_version": PIPELINE_VERSION,
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }

    def write(self, metadata: dict[str, Any], out_dir: str | Path) -> str:
        p = Path(out_dir) / "metadata.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        return str(p)
