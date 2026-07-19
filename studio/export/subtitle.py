from __future__ import annotations
from pathlib import Path
from typing import Any
import json


def fmt_srt(t: float) -> str:
    ms = int(round(max(t, 0) * 1000))
    h = ms // 3600000
    ms %= 3600000
    m = ms // 60000
    ms %= 60000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_vtt(t: float) -> str:
    return fmt_srt(t).replace(",", ".")


class SubtitleEngine:
    def collect_cues(
        self, scenes: list[Any], language: str = "en"
    ) -> list[dict[str, Any]]:
        cues: list[dict[str, Any]] = []
        offset = 0.0
        for scene in scenes:
            dur = float(
                getattr(scene, "duration", getattr(scene, "duration_seconds", 0)) or 0
            )
            meta = getattr(scene, "metadata", {}) or {}
            clips = getattr(scene, "clips", ()) or meta.get("clips") or []
            if clips:
                for c in clips:
                    text = (
                        getattr(c, "metadata", {}).get("text")
                        if hasattr(c, "metadata")
                        else c.get("text", "")
                    )
                    cues.append(
                        {
                            "start": offset
                            + float(
                                getattr(
                                    c,
                                    "start",
                                    c.get("start", 0) if isinstance(c, dict) else 0,
                                )
                            ),
                            "end": offset
                            + float(
                                getattr(
                                    c,
                                    "end",
                                    c.get("end", 0) if isinstance(c, dict) else 0,
                                )
                                or getattr(c, "duration", 1)
                            ),
                            "speaker": getattr(
                                c,
                                "speaker",
                                c.get("speaker", None) if isinstance(c, dict) else None,
                            ),
                            "text": text
                            or f"Scene {getattr(scene,'scene_number', len(cues)+1)}",
                            "language": language,
                        }
                    )
            else:
                cues.append(
                    {
                        "start": offset,
                        "end": offset + max(dur, 1.0),
                        "speaker": "Narrator",
                        "text": meta.get(
                            "subtitle",
                            f"Scene {getattr(scene,'scene_number', len(cues)+1)}",
                        ),
                        "language": language,
                    }
                )
            offset += max(dur, 0)
        return cues

    def write(self, cues: list[dict[str, Any]], out_dir: str | Path) -> dict[str, str]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        srt = []
        vtt = ["WEBVTT\n"]
        for i, c in enumerate(cues, 1):
            text = (f"{c.get('speaker')}: " if c.get("speaker") else "") + str(
                c.get("text", "")
            )
            srt += [str(i), f"{fmt_srt(c['start'])} --> {fmt_srt(c['end'])}", text, ""]
            vtt += [f"{fmt_vtt(c['start'])} --> {fmt_vtt(c['end'])}", text, ""]
        (out / "episode.srt").write_text("\n".join(srt), encoding="utf-8")
        (out / "episode.vtt").write_text("\n".join(vtt), encoding="utf-8")
        (out / "subtitles.json").write_text(
            json.dumps(cues, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return {
            "srt": str(out / "episode.srt"),
            "vtt": str(out / "episode.vtt"),
            "json": str(out / "subtitles.json"),
        }
