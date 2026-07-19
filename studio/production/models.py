from __future__ import annotations
from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any
from studio.integration.contracts import EpisodeRequest, ScenePipelineResult


class ProductionMode(str, Enum):
    DRY_RUN = "dry_run"
    MOCK = "mock"
    PRODUCTION = "production"


class ProductionStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"


class ProductionStage(str, Enum):
    CREATED = "created"
    VALIDATING = "validating"
    LOADING_MEMORY = "loading_memory"
    PLANNING = "planning"
    STORYBOARDING = "storyboarding"
    DIRECTING = "directing"
    COMPOSING = "composing"
    PROMPTING = "prompting"
    QUEUEING = "queueing"
    RENDERING_VIDEO = "rendering_video"
    GENERATING_AUDIO = "generating_audio"
    ANIMATING = "animating"
    MERGING = "merging"
    EXPORTING = "exporting"
    FINALIZING = "finalizing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"


DEFAULT_STAGE_WEIGHTS = {
    "validation": 2,
    "memory": 3,
    "planning": 5,
    "storyboard": 5,
    "direction": 5,
    "composition": 5,
    "prompting": 5,
    "video": 35,
    "audio": 15,
    "animation": 10,
    "merge_export": 8,
    "finalization": 2,
}


def _clean(v: Any) -> Any:
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, Path):
        return str(v)
    if is_dataclass(v):
        return _clean(asdict(v))  # type: ignore[arg-type]
    if isinstance(v, dict):
        return {
            str(k): _clean(val) for k, val in sorted(v.items(), key=lambda i: str(i[0]))
        }
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 2
    initial_delay_seconds: float = 0.0
    backoff_multiplier: float = 2.0
    maximum_delay_seconds: float = 30.0
    retryable_error_codes: list[str] = field(
        default_factory=lambda: ["pipeline_failed", "scene_failed", "provider_error"]
    )
    stage_overrides: dict[str, Any] = field(default_factory=dict)
    scene_overrides: dict[str, Any] = field(default_factory=dict)
    provider_overrides: dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass(frozen=True)
class ProductionOptions:
    mode: ProductionMode = ProductionMode.DRY_RUN
    continue_on_optional_failure: bool = True
    animation_enabled: bool = True
    subtitles_enabled: bool = True
    thumbnail_enabled: bool = True
    strict_final_validation: bool = True
    maximum_parallel_scenes: int = 1
    stage_weights: dict[str, int] = field(
        default_factory=lambda: dict(DEFAULT_STAGE_WEIGHTS)
    )
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    pause_poll_interval: float = 0.2
    cancellation_timeout: float = 5.0
    health_check_timeout: float = 5.0
    save_memory_after_completion: bool = True

    def __post_init__(self):
        if not isinstance(self.mode, ProductionMode):
            object.__setattr__(self, "mode", ProductionMode(self.mode))
        if isinstance(self.retry_policy, dict):
            object.__setattr__(
                self, "retry_policy", RetryPolicy.from_dict(self.retry_policy)
            )

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass(frozen=True)
class ProductionRequest:
    episode: EpisodeRequest
    options: ProductionOptions = field(default_factory=ProductionOptions)
    episode_id: str | None = None

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        return cls(
            EpisodeRequest.from_dict(d["episode"]),
            ProductionOptions.from_dict(d.get("options", {})),
            d.get("episode_id"),
        )


@dataclass
class SceneProductionState:
    scene_id: str
    scene_number: int
    status: ProductionStatus = ProductionStatus.CREATED
    completed_stages: list[str] = field(default_factory=list)
    outputs: dict[str, str] = field(default_factory=dict)
    attempts: int = 0

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        d = dict(d)
        d["status"] = ProductionStatus(d.get("status", "created"))
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass(frozen=True)
class ProductionWarning:
    code: str
    message: str
    stage: str | None = None
    scene_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass(frozen=True)
class ProductionFailure(ProductionWarning):
    recoverable: bool = False


@dataclass(frozen=True)
class ProductionEvent:
    type: str
    episode_id: str
    stage: str | None = None
    scene_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass
class ProductionResult:
    episode_id: str
    status: ProductionStatus
    manifest_path: str
    scene_results: list[ScenePipelineResult] = field(default_factory=list)
    export_outputs: dict[str, str] = field(default_factory=dict)
    warnings: list[ProductionWarning] = field(default_factory=list)
    failures: list[ProductionFailure] = field(default_factory=list)
    progress: float = 0.0

    def to_dict(self):
        return _clean(self)

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["episode_id"],
            ProductionStatus(d["status"]),
            d["manifest_path"],
            [ScenePipelineResult.from_dict(s) for s in d.get("scene_results", [])],
            d.get("export_outputs", {}),
            [ProductionWarning.from_dict(w) for w in d.get("warnings", [])],
            [ProductionFailure(**f) for f in d.get("failures", [])],
            d.get("progress", 0.0),
        )
