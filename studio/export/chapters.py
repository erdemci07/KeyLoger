from __future__ import annotations
from pathlib import Path
from typing import Any
import csv
import json


def stamp(t: float) -> str:
    s = int(t)
    return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"


class ChapterEngine:
    def generate(self, scenes: list[Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        offset = 0.0
        for s in scenes:
            n = getattr(s, "scene_number", len(out) + 1)
            title = (getattr(s, "metadata", {}) or {}).get("title", f"Scene {n}")
            out.append(
                {
                    "scene_number": n,
                    "title": title,
                    "start": offset,
                    "youtube": f"{stamp(offset)} {title}",
                }
            )
            offset += float(
                getattr(s, "duration", getattr(s, "duration_seconds", 0)) or 0
            )
        return out

    def write(
        self, chapters: list[dict[str, Any]], out_dir: str | Path
    ) -> dict[str, str]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "chapters.json").write_text(
            json.dumps(chapters, indent=2), encoding="utf-8"
        )
        (out / "chapters.txt").write_text(
            "\n".join(c["youtube"] for c in chapters) + "\n", encoding="utf-8"
        )
        with (out / "chapters.csv").open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(
                f, ["scene_number", "title", "start", "youtube"]
            ).writeheader()
            csv.DictWriter(f, ["scene_number", "title", "start", "youtube"]).writerows(
                chapters
            )
        return {
            "json": str(out / "chapters.json"),
            "youtube": str(out / "chapters.txt"),
            "csv": str(out / "chapters.csv"),
        }
