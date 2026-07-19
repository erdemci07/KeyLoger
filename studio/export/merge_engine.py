from __future__ import annotations
from pathlib import Path
from threading import RLock
from typing import Any
import shutil
import subprocess
from .cache import ExportCache
from .chapters import ChapterEngine
from .exporter import ExportProfile, get_profile
from .manifest import atomic_write_json, load_json
from .metadata import MetadataEngine
from .subtitle import SubtitleEngine
from .thumbnail import ThumbnailEngine
from .validator import ExportValidator


class MergeEngine:
    def __init__(
        self,
        output_root: str | Path = "runtime/output",
        cache: ExportCache | None = None,
    ) -> None:
        self.output_root = Path(output_root)
        self.cache = cache or ExportCache()
        self.validator = ExportValidator()
        self.subtitles = SubtitleEngine()
        self.thumbnails = ThumbnailEngine()
        self.metadata = MetadataEngine()
        self.chapters = ChapterEngine()
        self._lock = RLock()

    def collect_scene_outputs(
        self, pipeline_result: Any | None = None, scenes: list[Any] | None = None
    ) -> list[Any]:
        items = list(scenes or getattr(pipeline_result, "scene_results", []) or [])
        return sorted(items, key=lambda s: int(getattr(s, "scene_number", 0)))

    def validate_episode(
        self, scenes: list[Any], require_files: bool = False
    ) -> list[str]:
        return self.validator.validate_episode(scenes, require_files)

    def _out(self, episode_id: str) -> Path:
        p = self.output_root / episode_id
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _ffmpeg(self) -> str | None:
        return shutil.which("ffmpeg")

    def merge_video(
        self,
        scenes: list[Any],
        out_dir: str | Path,
        profile: str | ExportProfile = "youtube",
        transition: str = "hard_cut",
        intro_clip: str | None = None,
        outro_clip: str | None = None,
        black_frame_seconds: float = 0.0,
    ) -> str:
        out = Path(out_dir) / "episode.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        videos = [
            getattr(s, "animated_video_path", None)
            or getattr(s, "video_output_path", None)
            for s in scenes
        ]
        ff = self._ffmpeg()
        if ff and all(v and Path(v).exists() for v in videos):
            list_file = out.parent / "video_concat.txt"
            clips = (
                ([intro_clip] if intro_clip else [])
                + videos
                + ([outro_clip] if outro_clip else [])
            )
            list_file.write_text(
                "".join(f"file '{Path(c).resolve()}'\n" for c in clips if c),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    ff,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(list_file),
                    "-c",
                    "copy",
                    str(out),
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        else:
            out.write_bytes(
                ("mock-video-merge\n" + "\n".join(str(v) for v in videos)).encode()
            )
        return str(out)

    def merge_audio(
        self,
        scenes: list[Any],
        out_dir: str | Path,
        normalize: bool = True,
        fade: float = 0.0,
        crossfade: float = 0.0,
    ) -> str:
        out = Path(out_dir) / "episode.wav"
        audios = [
            getattr(s, "scene_wav_path", None) or getattr(s, "audio_output_path", None)
            for s in scenes
        ]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(
            ("mock-audio-merge\n" + "\n".join(str(a) for a in audios)).encode()
        )
        return str(out)

    def merge_subtitles(
        self, scenes: list[Any], out_dir: str | Path, language: str = "en"
    ) -> dict[str, str]:
        return self.subtitles.write(
            self.subtitles.collect_cues(scenes, language), out_dir
        )

    def generate_thumbnail(
        self, out_dir: str | Path, title: str, template: dict | None = None
    ) -> str:
        return self.thumbnails.generate_episode_thumbnail(out_dir, title, template)

    def generate_metadata(
        self,
        episode_id: str,
        title: str,
        scenes: list[Any],
        duration: float,
        out_dir: str | Path,
        provider_info: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> str:
        return self.metadata.write(
            self.metadata.generate(
                episode_id, title, scenes, duration, provider_info, extra
            ),
            out_dir,
        )

    def generate_chapters(
        self, scenes: list[Any], out_dir: str | Path
    ) -> dict[str, str]:
        return self.chapters.write(self.chapters.generate(scenes), out_dir)

    def export_episode(
        self,
        episode_id: str,
        title: str,
        pipeline_result: Any | None = None,
        scenes: list[Any] | None = None,
        profile: str | ExportProfile = "youtube",
        resume: bool = True,
        **opts: Any,
    ) -> dict[str, Any]:
        with self._lock:
            prof = get_profile(profile)
            sc = self.collect_scene_outputs(pipeline_result, scenes)
            self.validate_episode(sc, opts.get("require_files", False))
            out = self._out(episode_id)
            fp = self.cache.fingerprint(
                {
                    "episode_id": episode_id,
                    "profile": prof.name,
                    "scenes": [getattr(s, "to_dict", lambda: vars(s))() for s in sc],
                    "opts": opts,
                }
            )
            man_path = out / "manifest.json"
            man = load_json(
                man_path, {"completed_steps": [], "artifacts": {}, "fingerprint": fp}
            )
            if (
                resume
                and man.get("fingerprint") == fp
                and man.get("status") == "completed"
            ):
                return man
            done = set(man.get("completed_steps", []))
            artifacts = man.get("artifacts", {})
            duration = sum(
                float(getattr(s, "duration", getattr(s, "duration_seconds", 0)) or 0)
                for s in sc
            )
            if "video" not in done:
                artifacts["video"] = self.merge_video(sc, out, prof)
                done.add("video")
            if "audio" not in done:
                artifacts["audio"] = self.merge_audio(sc, out)
                done.add("audio")
            if prof.include_subtitles and "subtitles" not in done:
                artifacts.update(
                    self.merge_subtitles(sc, out, opts.get("language", "en"))
                )
                done.add("subtitles")
            if prof.include_thumbnail and "thumbnail" not in done:
                artifacts["thumbnail"] = self.generate_thumbnail(
                    out, title, opts.get("thumbnail_template")
                )
                done.add("thumbnail")
            if prof.include_metadata and "metadata" not in done:
                artifacts["metadata"] = self.generate_metadata(
                    episode_id,
                    title,
                    sc,
                    duration,
                    out,
                    opts.get("provider_info"),
                    opts,
                )
                done.add("metadata")
            if "chapters" not in done:
                artifacts.update(
                    {
                        f"chapters_{k}": v
                        for k, v in self.generate_chapters(sc, out).items()
                    }
                )
                done.add("chapters")
            man = {
                "episode_id": episode_id,
                "profile": prof.name,
                "status": "completed",
                "completed_steps": sorted(done),
                "artifacts": artifacts,
                "fingerprint": fp,
                "duration": duration,
            }
            atomic_write_json(man_path, man)
            self.cache.set(episode_id, prof.name, man)
            return man

    def resume_export(
        self, episode_id: str, title: str, **kwargs: Any
    ) -> dict[str, Any]:
        return self.export_episode(episode_id, title, resume=True, **kwargs)

    def clear_cache(self, episode_id: str | None = None) -> None:
        self.cache.clear(episode_id)

    def health_check(self) -> dict[str, Any]:
        return {
            "ok": True,
            "ffmpeg": bool(self._ffmpeg()),
            "output_root": str(self.output_root),
        }
