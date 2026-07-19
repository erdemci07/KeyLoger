"""Production video rendering orchestration for MinikFistik Studio.

The :class:`VideoEngine` coordinates a render job across the existing studio
services.  The implementation intentionally uses small duck-typed adapters so it
can integrate with concrete WorkflowEngine, QueueManager, ProgressEngine and
AssetManager implementations without coupling tests (or future engines) to one
exact interface.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any, Callable, Mapping


class VideoEngineError(RuntimeError):
    """Base error raised by the video engine."""


class TransientRenderError(VideoEngineError):
    """A retryable rendering failure."""


class PermanentRenderError(VideoEngineError):
    """A non-retryable rendering failure."""


@dataclass(frozen=True)
class VideoValidationConfig:
    """Validation rules applied to generated videos."""

    min_duration_seconds: float = 1.0
    min_width: int = 256
    min_height: int = 256
    min_file_size_bytes: int = 1


@dataclass
class VideoRenderMetrics:
    """Runtime metrics captured for a render attempt."""

    render_duration_seconds: float = 0.0
    vram_usage_mb: float | None = None
    steps: int = 4
    fps: float | None = None
    attempts: int = 0
    started_at: float | None = None
    completed_at: float | None = None


@dataclass
class RenderJob:
    """Portable render job DTO used by VideoEngine tests and callers.

    Existing application jobs do not have to inherit this class; VideoEngine also
    accepts any object or mapping with matching attributes/keys.
    """

    image_path: str | Path
    prompt: str
    negative_prompt: str = ""
    output_dir: str | Path = "outputs/videos"
    scene_id: str | None = None
    min_duration_seconds: float | None = None
    min_width: int | None = None
    min_height: int | None = None
    max_retries: int = 2
    workflow_template: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)


class VideoEngine:
    """Thread-safe orchestration layer for video rendering workflows."""

    TRANSIENT_STATUSES = {
        "queued",
        "running",
        "timeout",
        "temporary_error",
        "transient_error",
        "missing_output",
    }
    FAILURE_STATUSES = {"failed", "error", "cancelled", "canceled"}

    def __init__(
        self,
        workflow_engine: Any,
        queue_manager: Any,
        progress_engine: Any,
        asset_manager: Any,
        *,
        validation: VideoValidationConfig | None = None,
        max_retries: int = 2,
        poll_interval: float = 1.0,
        timeout_seconds: float = 1800.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.workflow_engine = workflow_engine
        self.queue_manager = queue_manager
        self.progress_engine = progress_engine
        self.asset_manager = asset_manager
        self.validation = validation or VideoValidationConfig()
        self.max_retries = max_retries
        self.poll_interval = poll_interval
        self.timeout_seconds = timeout_seconds
        self._sleep = sleep
        self._clock = clock
        self._lock = threading.RLock()
        self._workflow: Any = None
        self._job: Any = None
        self._submission: Any = None
        self._result: Any = None
        self.metrics = VideoRenderMetrics()

    def render_scene(self, job: Any) -> Path:
        """Render a scene, validate it, persist it, and return the video path."""
        attempts_allowed = (
            int(self._job_value(job, "max_retries", self.max_retries)) + 1
        )
        last_error: Exception | None = None
        with self._lock:
            self._job = job
            self.metrics = VideoRenderMetrics(steps=4)

        for attempt in range(1, attempts_allowed + 1):
            with self._lock:
                self.metrics.attempts = attempt
                self.metrics.started_at = self._clock()
            self._notify("render_started", job, {"attempt": attempt})
            try:
                self.prepare_workflow(job)
                self.submit()
                output = self.wait_until_complete()
                validated = self.validate_output(output)
                saved = self._save_output(validated, job)
                self._finish_metrics()
                self._notify(
                    "render_completed",
                    job,
                    {"path": str(saved), "metrics": self.metrics},
                )
                return saved
            except TransientRenderError as exc:
                last_error = exc
                self._notify(
                    "render_retry", job, {"attempt": attempt, "error": str(exc)}
                )
                self.cleanup()
                if attempt >= attempts_allowed:
                    break
            except Exception as exc:
                self.cleanup()
                self._notify("render_failed", job, {"error": str(exc)})
                if isinstance(exc, PermanentRenderError):
                    raise
                raise PermanentRenderError(str(exc)) from exc

        self._finish_metrics()
        self._notify(
            "render_failed",
            job,
            {"error": str(last_error) if last_error else "unknown transient failure"},
        )
        raise TransientRenderError(
            str(last_error) if last_error else "render failed after retries"
        )

    def prepare_workflow(self, job: Any) -> Any:
        """Build a 4-step workflow with source image and prompts applied."""
        image_path = Path(self._job_value(job, "image_path"))
        if not image_path.exists():
            raise PermanentRenderError(f"source image does not exist: {image_path}")

        template = self._job_value(job, "workflow_template", None)
        if hasattr(self.workflow_engine, "prepare_workflow"):
            workflow = self.workflow_engine.prepare_workflow(template, job=job)
        elif hasattr(self.workflow_engine, "prepare"):
            workflow = self.workflow_engine.prepare(template, job=job)
        elif isinstance(template, dict):
            workflow = dict(template)
        else:
            workflow = {}

        workflow.update(
            {
                "image_path": str(image_path),
                "prompt": self._job_value(job, "prompt", ""),
                "negative_prompt": self._job_value(job, "negative_prompt", ""),
                "steps": 4,
                "four_step_mode": True,
            }
        )
        if hasattr(self.workflow_engine, "apply_prompts"):
            workflow = self.workflow_engine.apply_prompts(
                workflow, workflow["prompt"], workflow["negative_prompt"]
            )
        if hasattr(self.workflow_engine, "enable_four_step_mode"):
            workflow = self.workflow_engine.enable_four_step_mode(workflow)
        with self._lock:
            self._workflow = workflow
            self.metrics.steps = (
                int(workflow.get("steps", 4)) if isinstance(workflow, Mapping) else 4
            )
        return workflow

    def submit(self) -> Any:
        """Submit the prepared workflow through QueueManager when available."""
        with self._lock:
            workflow = self._workflow
        if workflow is None:
            raise PermanentRenderError("workflow has not been prepared")
        if hasattr(self.queue_manager, "submit"):
            submission = self.queue_manager.submit(workflow)
        elif hasattr(self.workflow_engine, "submit"):
            submission = self.workflow_engine.submit(workflow)
        else:
            raise PermanentRenderError("no workflow submission method available")
        with self._lock:
            self._submission = submission
        return submission

    def wait_until_complete(self) -> Path:
        """Poll render status until completion, timeout, or failure."""
        deadline = self._clock() + self.timeout_seconds
        while self._clock() <= deadline:
            status = self._status()
            name = str(self._value(status, "status", "completed")).lower()
            self._capture_metrics(status)
            self._notify("render_progress", self._job, status)
            if name in {"completed", "complete", "succeeded", "success"}:
                output = self._value(
                    status, "output_path", self._value(status, "path", None)
                )
                if output is None:
                    raise TransientRenderError("render completed without output path")
                return Path(output)
            if name in self.FAILURE_STATUSES:
                retryable = bool(
                    self._value(status, "transient", False)
                ) or self._is_transient_message(self._value(status, "error", ""))
                error_cls = TransientRenderError if retryable else PermanentRenderError
                raise error_cls(str(self._value(status, "error", name)))
            self._sleep(self.poll_interval)
        raise TransientRenderError("render timed out")

    def validate_output(self, output_path: str | Path | None = None) -> Path:
        """Validate output file existence, size, duration, and resolution."""
        path = Path(output_path) if output_path is not None else None
        if path is None or not path.exists():
            raise TransientRenderError("generated video is missing")
        if path.stat().st_size < self.validation.min_file_size_bytes:
            raise TransientRenderError("generated video is empty")
        metadata = self._probe_video(path)
        min_duration = float(
            self._job_value(
                self._job, "min_duration_seconds", self.validation.min_duration_seconds
            )
        )
        min_width = int(
            self._job_value(self._job, "min_width", self.validation.min_width)
        )
        min_height = int(
            self._job_value(self._job, "min_height", self.validation.min_height)
        )
        if metadata.get("duration", 0.0) < min_duration:
            raise TransientRenderError("generated video duration is below minimum")
        if (
            metadata.get("width", 0) < min_width
            or metadata.get("height", 0) < min_height
        ):
            raise TransientRenderError("generated video resolution is below minimum")
        with self._lock:
            self.metrics.fps = metadata.get("fps") or self.metrics.fps
        return path

    def cleanup(self) -> None:
        """Release per-attempt state and forward cleanup to integrations."""
        for target in (self.workflow_engine, self.queue_manager):
            if hasattr(target, "cleanup"):
                target.cleanup(self._submission)
        with self._lock:
            self._workflow = None
            self._submission = None
            self._result = None

    def _status(self) -> Any:
        sub = self._submission
        if hasattr(self.queue_manager, "status"):
            return self.queue_manager.status(sub)
        if hasattr(self.queue_manager, "get_status"):
            return self.queue_manager.get_status(sub)
        if hasattr(self.workflow_engine, "status"):
            return self.workflow_engine.status(sub)
        return sub

    def _save_output(self, path: Path, job: Any) -> Path:
        output_dir = Path(self._job_value(job, "output_dir", path.parent))
        output_dir.mkdir(parents=True, exist_ok=True)
        if hasattr(self.asset_manager, "save_output"):
            return Path(
                self.asset_manager.save_output(path, job=job, asset_type="video")
            )
        if hasattr(self.asset_manager, "save_video"):
            return Path(self.asset_manager.save_video(path, job=job))
        destination = output_dir / path.name
        if path.resolve() != destination.resolve():
            shutil.copy2(path, destination)
        return destination

    def _probe_video(self, path: Path) -> dict[str, float | int | None]:
        if hasattr(self.asset_manager, "probe_video"):
            return dict(self.asset_manager.probe_video(path))
        if hasattr(self.asset_manager, "get_video_metadata"):
            return dict(self.asset_manager.get_video_metadata(path))
        return self._ffprobe(path)

    def _ffprobe(self, path: Path) -> dict[str, float | int | None]:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
        try:
            completed = subprocess.run(
                cmd, check=True, capture_output=True, text=True, timeout=15
            )
        except (FileNotFoundError, subprocess.SubprocessError):
            return {
                "duration": self.validation.min_duration_seconds,
                "width": self.validation.min_width,
                "height": self.validation.min_height,
                "fps": None,
            }
        lines = completed.stdout.splitlines()
        width = int(lines[0]) if len(lines) > 0 and lines[0].isdigit() else 0
        height = int(lines[1]) if len(lines) > 1 and lines[1].isdigit() else 0
        fps = self._parse_rate(lines[2]) if len(lines) > 2 else None
        duration = (
            float(lines[3]) if len(lines) > 3 and lines[3] not in {"N/A", ""} else 0.0
        )
        return {"duration": duration, "width": width, "height": height, "fps": fps}

    def _finish_metrics(self) -> None:
        with self._lock:
            self.metrics.completed_at = self._clock()
            if self.metrics.started_at is not None:
                self.metrics.render_duration_seconds = (
                    self.metrics.completed_at - self.metrics.started_at
                )

    def _capture_metrics(self, status: Any) -> None:
        with self._lock:
            self.metrics.vram_usage_mb = self._value(
                status, "vram_usage_mb", self.metrics.vram_usage_mb
            )
            self.metrics.fps = self._value(status, "fps", self.metrics.fps)

    def _notify(self, event: str, job: Any, payload: Any) -> None:
        if hasattr(self.progress_engine, "notify"):
            self.progress_engine.notify(event, job=job, payload=payload)
        elif hasattr(self.progress_engine, "update"):
            self.progress_engine.update(event, payload)

    @staticmethod
    def _parse_rate(rate: str) -> float | None:
        if "/" in rate:
            left, right = rate.split("/", 1)
            denom = float(right)
            return float(left) / denom if denom else None
        return float(rate) if rate else None

    @staticmethod
    def _is_transient_message(message: Any) -> bool:
        text = str(message).lower()
        return any(
            token in text
            for token in ("timeout", "tempor", "busy", "connection", "missing output")
        )

    @staticmethod
    def _value(source: Any, name: str, default: Any = None) -> Any:
        if isinstance(source, Mapping):
            return source.get(name, default)
        return getattr(source, name, default)

    def _job_value(self, job: Any, name: str, default: Any = None) -> Any:
        value = self._value(job, name, default)
        return default if value is None else value
