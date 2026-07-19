"""Asset management for MinikFistik Studio episode exports."""

from __future__ import annotations

import json
import re
import shutil
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_EPISODE_PATTERN = re.compile(r"^Episode_(\d{4})$")
_SCENE_PATTERN_TEMPLATE = r"^scene(?P<number>\d{{2,}})\.{extension}$"


@dataclass(slots=True)
class EpisodeMetadata:
    """Serializable metadata written for every generated episode."""

    episode_id: str
    created_at: str
    resolution: str
    fps: float
    scene_count: int
    duration: float
    workflow_version: str
    generator_version: str
    status: str


class AssetManager:
    """Create and resolve production-safe paths for episode assets.

    The manager owns one episode directory at a time. Call :meth:`create_episode`
    before requesting paths. Episode allocation is guarded by a process-local lock
    and uses atomic directory creation so concurrent workers do not overwrite each
    other.
    """

    _episode_lock = threading.Lock()

    def __init__(
        self,
        export_root: str | Path = "exports",
        *,
        resolution: str = "1920x1080",
        fps: float = 24.0,
        scene_count: int = 0,
        duration: float = 0.0,
        workflow_version: str = "1.0.0",
        generator_version: str = "1.0.0",
        status: str = "created",
    ) -> None:
        self.export_root = Path(export_root)
        self.resolution = resolution
        self.fps = fps
        self.scene_count = scene_count
        self.duration = duration
        self.workflow_version = workflow_version
        self.generator_version = generator_version
        self.status = status
        self._episode_dir: Path | None = None
        self._metadata: EpisodeMetadata | None = None
        self._state_lock = threading.RLock()

    @property
    def episode_dir(self) -> Path:
        """Return the active episode directory."""

        if self._episode_dir is None:
            raise RuntimeError(
                "create_episode() must be called before resolving asset paths"
            )
        return self._episode_dir

    @property
    def episode_id(self) -> str:
        """Return the active episode identifier."""

        return self.episode_dir.name

    @property
    def metadata(self) -> EpisodeMetadata:
        """Return the metadata generated for the active episode."""

        if self._metadata is None:
            raise RuntimeError(
                "create_episode() must be called before reading metadata"
            )
        return self._metadata

    def create_episode(self) -> Path:
        """Create the next available ``Episode_xxxx`` folder and metadata file."""

        with self._state_lock:
            if self._episode_dir is not None:
                return self._episode_dir

            self.export_root.mkdir(parents=True, exist_ok=True)
            with self._episode_lock:
                episode_dir = self._allocate_episode_dir()

            self._episode_dir = episode_dir
            self._create_standard_directories()
            self._metadata = self._build_metadata(episode_dir.name)
            self._write_json(self.get_storyboard_path(), {})
            self._write_json(self.get_script_path(), {})
            self._write_json(self.get_metadata_path(), asdict(self._metadata))
            return episode_dir

    def get_scene_path(self, scene_number: int, extension: str) -> Path:
        """Return a scene asset path such as ``scenes/scene04.mp4``."""

        if scene_number < 1:
            raise ValueError("scene_number must be greater than zero")
        safe_extension = self._normalize_extension(extension)
        return self.episode_dir / "scenes" / f"scene{scene_number:02d}.{safe_extension}"

    def get_storyboard_path(self) -> Path:
        return self.episode_dir / "storyboard.json"

    def get_script_path(self) -> Path:
        return self.episode_dir / "script.json"

    def get_metadata_path(self) -> Path:
        return self.episode_dir / "metadata.json"

    def get_final_video_path(self) -> Path:
        return self.episode_dir / "merged" / "episode.mp4"

    def get_thumbnail_path(self) -> Path:
        return self.episode_dir / "thumbs" / "thumbnail.png"

    def cleanup_temp(self) -> None:
        """Remove temporary files and folders inside the active episode."""

        temp_dir = self.episode_dir / "temp"
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        for temp_file in self.episode_dir.rglob("*.tmp"):
            if temp_file.is_file():
                temp_file.unlink()

    def get_next_scene_number(self, extension: str = "mp4") -> int:
        """Return the next scene number for resume-aware generation."""

        scenes_dir = self.episode_dir / "scenes"
        safe_extension = self._normalize_extension(extension)
        pattern = re.compile(
            _SCENE_PATTERN_TEMPLATE.format(extension=re.escape(safe_extension))
        )
        completed = [
            int(match.group("number"))
            for path in scenes_dir.iterdir()
            if path.is_file() and (match := pattern.match(path.name))
        ]
        return max(completed, default=0) + 1

    def _allocate_episode_dir(self) -> Path:
        next_number = self._find_next_episode_number()
        while True:
            episode_dir = self.export_root / f"Episode_{next_number:04d}"
            try:
                episode_dir.mkdir()
                return episode_dir
            except FileExistsError:
                next_number += 1

    def _find_next_episode_number(self) -> int:
        numbers: list[int] = []
        for child in self.export_root.iterdir():
            if child.is_dir() and (match := _EPISODE_PATTERN.match(child.name)):
                numbers.append(int(match.group(1)))
        return max(numbers, default=0) + 1

    def _create_standard_directories(self) -> None:
        for directory in ("scenes", "merged", "thumbs", "logs", "temp"):
            (self.episode_dir / directory).mkdir(exist_ok=True)

    def _build_metadata(self, episode_id: str) -> EpisodeMetadata:
        return EpisodeMetadata(
            episode_id=episode_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            resolution=self.resolution,
            fps=self.fps,
            scene_count=self.scene_count,
            duration=self.duration,
            workflow_version=self.workflow_version,
            generator_version=self.generator_version,
            status=self.status,
        )

    @staticmethod
    def _normalize_extension(extension: str) -> str:
        cleaned = extension.strip().lower().lstrip(".")
        if not cleaned or not re.fullmatch(r"[a-z0-9]+", cleaned):
            raise ValueError("extension must contain only letters and numbers")
        return cleaned

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
