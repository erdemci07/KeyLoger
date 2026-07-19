"""Small shared contracts for the production pipeline integration layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

PIPELINE_VERSION = "1.0"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class PipelineStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    STORYBOARDING = "storyboarding"
    DIRECTING = "directing"
    COMPOSING = "composing"
    PROMPTING = "prompting"
    QUEUED = "queued"
    RENDERING_VIDEO = "rendering_video"
    GENERATING_AUDIO = "generating_audio"
    ANIMATING = "animating"
    MERGING = "merging"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class PipelineWarning:
    code: str
    message: str
    stage: str | None = None
    scene_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PipelineWarning":
        allowed = {"code", "message", "stage", "scene_id", "details"}
        return cls(**{k: data[k] for k in allowed if k in data})


@dataclass(frozen=True)
class PipelineErrorInfo:
    code: str
    message: str
    stage: str
    scene_id: str | None = None
    recoverable: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PipelineErrorInfo":
        allowed = {"code", "message", "stage", "scene_id", "recoverable", "details"}
        return cls(**{k: data[k] for k in allowed if k in data})


@dataclass(frozen=True)
class EpisodeRequest:
    episode_id: str
    title: str
    topic: str
    target_age: str = "4-6"
    language: str = "en"
    scene_count: int = 2
    plan: Any | None = None
    storyboard: Any | None = None
    output_directory: str | Path | None = None
    dry_run: bool = True
    mock_mode: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EpisodeRequest":
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{k: data[k] for k in allowed if k in data})


@dataclass
class PipelineContext:
    request: EpisodeRequest
    runtime_directory: Path
    manifest_path: Path
    configuration_fingerprint: str
    memory_context: dict[str, Any] = field(default_factory=dict)


@dataclass
class ScenePipelineResult:
    episode_id: str
    scene_id: str
    scene_number: int
    status: PipelineStatus = PipelineStatus.PENDING
    duration_seconds: float = 0.0
    prompt: str | None = None
    negative_prompt: str | None = None
    video_output_path: str | None = None
    audio_output_path: str | None = None
    warnings: list[PipelineWarning] = field(default_factory=list)
    errors: list[PipelineErrorInfo] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScenePipelineResult":
        clean = dict(data)
        clean["status"] = PipelineStatus(clean.get("status", PipelineStatus.PENDING))
        clean["warnings"] = [
            PipelineWarning.from_dict(w) for w in clean.get("warnings", [])
        ]
        clean["errors"] = [
            PipelineErrorInfo.from_dict(e) for e in clean.get("errors", [])
        ]
        return cls(**{k: v for k, v in clean.items() if k in cls.__dataclass_fields__})


@dataclass
class PipelineResult:
    episode_id: str
    status: PipelineStatus
    scene_results: list[ScenePipelineResult] = field(default_factory=list)
    manifest_path: str | None = None
    export_manifest_path: str | None = None
    warnings: list[PipelineWarning] = field(default_factory=list)
    errors: list[PipelineErrorInfo] = field(default_factory=list)
    completed_stages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PipelineResult":
        clean = dict(data)
        clean["status"] = PipelineStatus(clean.get("status", PipelineStatus.PENDING))
        clean["scene_results"] = [
            ScenePipelineResult.from_dict(s) for s in clean.get("scene_results", [])
        ]
        clean["warnings"] = [
            PipelineWarning.from_dict(w) for w in clean.get("warnings", [])
        ]
        clean["errors"] = [
            PipelineErrorInfo.from_dict(e) for e in clean.get("errors", [])
        ]
        return cls(**{k: v for k, v in clean.items() if k in cls.__dataclass_fields__})


def _clean(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if is_dataclass(value):
        return _clean(asdict(value))
    if isinstance(value, dict):
        return {
            str(k): _clean(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value
