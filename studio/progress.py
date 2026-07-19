"""Thread-safe persistent progress tracking for MinikFistik Studio.

The ProgressEngine records episode, stage, and scene generation progress in a
JSON-serializable form suitable for UI polling. It is intentionally independent
from any rendering backend and performs no network operations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Any


def _utc_now() -> str:
    """Return the current UTC timestamp as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _clamp_percent(percent: float | int | None) -> float:
    """Clamp a percentage value to the inclusive range 0..100."""
    if percent is None:
        return 0.0
    return round(max(0.0, min(100.0, float(percent))), 1)


def format_duration(seconds: float | int | None) -> str:
    """Format a duration in seconds as a compact human-readable string.

    Examples:
        65 -> "1m 5s"
        3661 -> "1h 1m 1s"
        None -> "Calculating..."
    """
    if seconds is None:
        return "Calculating..."
    total = max(0, int(round(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}h")
    if minutes or hours:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def format_eta(seconds: float | int | None) -> str:
    """Format an ETA value or return a calculating placeholder."""
    return format_duration(seconds)


@dataclass
class ProgressState:
    """Serializable state describing the current episode generation progress."""

    stage: str | None = None
    message: str | None = None
    current_scene: int | None = None
    total_scenes: int = 0
    completed_scenes: int = 0
    failed_scenes: int = 0
    overall_percent: float = 0.0
    scene_percent: float = 0.0
    elapsed_seconds: int = 0
    estimated_remaining_seconds: int | None = None
    started_at: str | None = None
    updated_at: str | None = None
    is_running: bool = False
    is_completed: bool = False
    has_error: bool = False
    error_message: str | None = None


class ProgressEngine:
    """Thread-safe progress tracker with atomic JSON persistence."""

    def __init__(self, progress_path: str | Path = "runtime/progress.json") -> None:
        self.progress_path = Path(progress_path)
        self._lock = threading.RLock()
        self._state = ProgressState()
        self._output_path: str | None = None
        self._started_monotonic: float | None = None
        self._scene_started_monotonic: dict[int, float] = {}
        self._scene_durations: list[float] = []
        self._completed_scene_numbers: set[int] = set()
        self._failed_scene_numbers: set[int] = set()

    def start_episode(self, total_scenes: int) -> None:
        """Start tracking a new episode with the given number of scenes."""
        with self._lock:
            now = _utc_now()
            self._state = ProgressState(
                stage="episode",
                message="Episode generation started",
                total_scenes=max(0, int(total_scenes)),
                started_at=now,
                updated_at=now,
                is_running=True,
            )
            self._output_path = None
            self._started_monotonic = time.monotonic()
            self._scene_started_monotonic.clear()
            self._scene_durations.clear()
            self._completed_scene_numbers.clear()
            self._failed_scene_numbers.clear()
            self._recalculate_locked()
            self._persist_locked()

    def start_stage(self, stage: str, message: str) -> None:
        """Mark a generation stage as started."""
        with self._lock:
            self._state.stage = stage
            self._state.message = message
            self._state.is_running = True
            self._touch_locked()

    def start_scene(self, scene_number: int, message: str) -> None:
        """Mark a scene as started."""
        with self._lock:
            scene = int(scene_number)
            self._state.current_scene = scene
            self._state.message = message
            self._state.scene_percent = 0.0
            self._state.is_running = True
            self._scene_started_monotonic[scene] = time.monotonic()
            self._touch_locked()

    def update_scene_progress(
        self, percent: float | int, message: str | None = None
    ) -> None:
        """Update progress for the current scene."""
        with self._lock:
            self._state.scene_percent = _clamp_percent(percent)
            if message is not None:
                self._state.message = message
            self._touch_locked()

    def complete_scene(
        self, scene_number: int, duration_seconds: float | int | None = None
    ) -> None:
        """Mark a scene as completed and record its duration."""
        with self._lock:
            scene = int(scene_number)
            if scene not in self._completed_scene_numbers:
                self._completed_scene_numbers.add(scene)
                self._failed_scene_numbers.discard(scene)
            if duration_seconds is None:
                started = self._scene_started_monotonic.get(scene)
                duration = time.monotonic() - started if started is not None else None
            else:
                duration = float(duration_seconds)
            if duration is not None:
                self._scene_durations.append(max(0.0, duration))
            self._state.completed_scenes = len(self._completed_scene_numbers)
            self._state.failed_scenes = len(self._failed_scene_numbers)
            if self._state.current_scene == scene:
                self._state.scene_percent = 100.0
            self._state.message = f"Scene {scene} completed"
            self._touch_locked()

    def fail_scene(self, scene_number: int, error: Exception | str) -> None:
        """Mark a scene as failed and record the error message."""
        with self._lock:
            scene = int(scene_number)
            self._failed_scene_numbers.add(scene)
            self._state.failed_scenes = len(self._failed_scene_numbers)
            self._state.has_error = True
            self._state.error_message = str(error)
            self._state.message = f"Scene {scene} failed: {error}"
            self._touch_locked()

    def complete_stage(self, message: str | None = None) -> None:
        """Mark the current stage as completed."""
        with self._lock:
            if message is not None:
                self._state.message = message
            self._touch_locked()

    def complete_episode(self, output_path: str | Path | None = None) -> None:
        """Mark the episode as completed."""
        with self._lock:
            self._output_path = str(output_path) if output_path is not None else None
            self._state.stage = "completed"
            self._state.message = "Episode generation completed"
            self._state.scene_percent = 100.0
            self._state.overall_percent = 100.0
            self._state.estimated_remaining_seconds = 0
            self._state.is_running = False
            self._state.is_completed = True
            self._state.has_error = False
            self._state.error_message = None
            self._touch_locked(recalculate=False)

    def fail_episode(self, error: Exception | str) -> None:
        """Mark the episode as failed."""
        with self._lock:
            self._state.is_running = False
            self._state.is_completed = False
            self._state.has_error = True
            self._state.error_message = str(error)
            self._state.message = f"Episode failed: {error}"
            self._touch_locked()

    def reset(self) -> None:
        """Clear progress state and persist the reset state."""
        with self._lock:
            self._state = ProgressState(updated_at=_utc_now())
            self._output_path = None
            self._started_monotonic = None
            self._scene_started_monotonic.clear()
            self._scene_durations.clear()
            self._completed_scene_numbers.clear()
            self._failed_scene_numbers.clear()
            self._persist_locked()

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable progress snapshot suitable for Gradio."""
        with self._lock:
            self._recalculate_locked()
            data = asdict(self._state)
            data["eta_text"] = format_eta(self._state.estimated_remaining_seconds)
            data["output_path"] = self._output_path
            return data

    def load_existing_state(self) -> dict[str, Any]:
        """Load persisted state safely and return the resulting snapshot."""
        with self._lock:
            try:
                data = json.loads(self.progress_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, TypeError):
                return self.snapshot()
            state_keys = set(ProgressState.__dataclass_fields__)
            clean = {key: data.get(key) for key in state_keys if key in data}
            try:
                self._state = ProgressState(**clean)
            except TypeError:
                self._state = ProgressState()
            self._state.is_running = False
            self._started_monotonic = None
            self._output_path = data.get("output_path")
            return self.snapshot()

    def _touch_locked(self, recalculate: bool = True) -> None:
        self._state.updated_at = _utc_now()
        if recalculate:
            self._recalculate_locked()
        self._persist_locked()

    def _recalculate_locked(self) -> None:
        if self._started_monotonic is not None:
            self._state.elapsed_seconds = max(
                0, int(time.monotonic() - self._started_monotonic)
            )
        total = max(0, self._state.total_scenes)
        if total:
            fractional = self._state.completed_scenes
            current = self._state.current_scene
            if current is not None and current not in self._completed_scene_numbers:
                fractional += self._state.scene_percent / 100.0
            self._state.overall_percent = _clamp_percent((fractional / total) * 100.0)
        else:
            self._state.overall_percent = 100.0 if self._state.is_completed else 0.0
        self._state.scene_percent = _clamp_percent(self._state.scene_percent)
        self._state.completed_scenes = (
            len(self._completed_scene_numbers) or self._state.completed_scenes
        )
        self._state.failed_scenes = (
            len(self._failed_scene_numbers) or self._state.failed_scenes
        )
        if self._scene_durations and total:
            remaining = max(
                0, total - self._state.completed_scenes - self._state.failed_scenes
            )
            avg = sum(self._scene_durations) / len(self._scene_durations)
            self._state.estimated_remaining_seconds = max(
                0, int(round(avg * remaining))
            )
        elif not self._state.is_completed:
            self._state.estimated_remaining_seconds = None

    def _persist_locked(self) -> None:
        self.progress_path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self._state)
        data["eta_text"] = format_eta(self._state.estimated_remaining_seconds)
        data["output_path"] = self._output_path
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self.progress_path.name}.",
            suffix=".tmp",
            dir=self.progress_path.parent,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                json.dump(data, tmp_file, ensure_ascii=False, indent=2)
                tmp_file.write("\n")
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_name, self.progress_path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)


_default_engine = ProgressEngine()


def get_progress_engine() -> ProgressEngine:
    """Return the process-wide progress engine instance."""
    return _default_engine


def get_progress_snapshot() -> dict[str, Any]:
    """Return the latest process-wide progress snapshot for UI polling."""
    return _default_engine.snapshot()
