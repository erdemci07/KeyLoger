from __future__ import annotations
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any
import json

EVENT_TYPES = {
    "lip_sync",
    "blink",
    "breathing",
    "idle_motion",
    "head_turn",
    "head_nod",
    "head_tilt",
    "smile",
    "surprise",
    "sad",
    "thinking",
    "wave",
    "point",
    "look_at",
    "look_away",
    "mouth_open",
    "mouth_close",
    "custom",
}
PRIORITY = {
    "lip_sync": 100,
    "wave": 90,
    "point": 90,
    "smile": 80,
    "surprise": 80,
    "sad": 80,
    "thinking": 80,
    "head_turn": 70,
    "head_nod": 70,
    "head_tilt": 70,
    "look_at": 60,
    "look_away": 60,
    "blink": 40,
    "breathing": 20,
    "idle_motion": 10,
    "mouth_open": 5,
    "mouth_close": 5,
    "custom": 50,
}


def _clean(v: Any) -> Any:
    if is_dataclass(v):
        return {k: _clean(x) for k, x in asdict(v).items()}  # type: ignore[arg-type]
    if isinstance(v, Path):
        return str(v)
    if isinstance(v, tuple):
        return [_clean(x) for x in v]
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _clean(v[k]) for k in sorted(v)}
    return v


class Serializable:
    def to_dict(self) -> dict[str, Any]:
        return _clean(self)

    def to_json(self) -> str:
        return json.dumps(
            self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )


@dataclass(frozen=True)
class AnimationWarning(Serializable):
    code: str
    message: str
    scene_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnimationFailure(Serializable):
    code: str
    message: str
    scene_id: str | None = None
    recoverable: bool = False
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnimationSettings(Serializable):
    strict_lipsync: bool = True
    enable_blinking: bool = True
    enable_breathing: bool = True
    enable_head_motion: bool = True
    enable_gestures: bool = True
    enable_gaze: bool = True
    enable_expressions: bool = True
    deterministic_seed: int = 1337
    duration_tolerance_seconds: float = 0.5
    provider_retry_count: int = 1
    provider_timeout_seconds: float = 120.0
    resolution: tuple[int, int] = (1920, 1080)
    fps: int = 24
    provider_options: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        x = dict(d)
        x["resolution"] = tuple(x.get("resolution", (1920, 1080)))
        return cls(**x)


@dataclass(frozen=True)
class ProviderCapabilities(Serializable):
    lip_sync: bool = False
    multi_character: bool = False
    facial_animation: bool = False
    head_motion: bool = False
    body_motion: bool = False
    expression_control: bool = False
    reference_image: bool = False
    reference_video: bool = False
    audio_driven: bool = False
    batch_processing: bool = False
    gpu_required: bool = False
    supported_video_formats: tuple[str, ...] = ("mp4",)
    supported_audio_formats: tuple[str, ...] = ("wav", "mp3")

    @classmethod
    def from_dict(cls, d):
        x = dict(d)
        x["supported_video_formats"] = tuple(x.get("supported_video_formats", ("mp4",)))
        x["supported_audio_formats"] = tuple(
            x.get("supported_audio_formats", ("wav", "mp3"))
        )
        return cls(**x)


@dataclass(frozen=True)
class AnimationEvent(Serializable):
    event_id: str
    scene_id: str
    character_id: str
    event_type: str
    start_time_seconds: float
    end_time_seconds: float
    intensity: float = 1.0
    priority: int | None = None
    source: str = "animation_engine"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"Unsupported animation event type: {self.event_type}")
        if (
            self.start_time_seconds < 0
            or self.end_time_seconds < 0
            or self.start_time_seconds > self.end_time_seconds
        ):
            raise ValueError(f"Invalid animation event timing: {self.event_id}")
        if self.priority is None:
            object.__setattr__(self, "priority", PRIORITY.get(self.event_type, 50))

    @classmethod
    def from_dict(cls, d):
        return cls(**dict(d))


@dataclass(frozen=True)
class CharacterAnimationTrack(Serializable):
    character_id: str
    events: tuple[AnimationEvent, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["character_id"],
            tuple(AnimationEvent.from_dict(e) for e in d.get("events", ())),
            d.get("metadata", {}),
        )


class LipSyncTrack(CharacterAnimationTrack):
    pass


class BlinkTrack(CharacterAnimationTrack):
    pass


class BreathingTrack(CharacterAnimationTrack):
    pass


class HeadMotionTrack(CharacterAnimationTrack):
    pass


class GestureTrack(CharacterAnimationTrack):
    pass


class ExpressionTrack(CharacterAnimationTrack):
    pass


class GazeTrack(CharacterAnimationTrack):
    pass


@dataclass(frozen=True)
class AnimationTimeline(Serializable):
    timeline_id: str
    episode_id: str
    scene_id: str
    duration_seconds: float
    tracks: tuple[CharacterAnimationTrack, ...] = ()
    warnings: tuple[AnimationWarning, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def events(self) -> tuple[AnimationEvent, ...]:
        return tuple(
            sorted(
                [e for t in self.tracks for e in t.events],
                key=lambda e: (
                    round(e.start_time_seconds, 6),
                    -int(e.priority or 0),
                    round(e.end_time_seconds, 6),
                    e.character_id,
                    e.event_type,
                    e.event_id,
                ),
            )
        )

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["timeline_id"],
            d["episode_id"],
            d["scene_id"],
            float(d["duration_seconds"]),
            tuple(CharacterAnimationTrack.from_dict(t) for t in d.get("tracks", ())),
            tuple(AnimationWarning(**w) for w in d.get("warnings", ())),
            d.get("metadata", {}),
        )


@dataclass(frozen=True)
class AnimationRequest(Serializable):
    episode_id: str
    scene_id: str
    scene_number: int
    input_video_path: str
    input_audio_path: str | None
    output_path: str
    scene_duration_seconds: float
    character_ids: tuple[str, ...] = ()
    speaker_to_character: dict[str, str] = field(default_factory=dict)
    timeline: AnimationTimeline | None = None
    settings: AnimationSettings = field(default_factory=AnimationSettings)
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        x = dict(d)
        x["character_ids"] = tuple(x.get("character_ids", ()))
        x["timeline"] = (
            AnimationTimeline.from_dict(x["timeline"]) if x.get("timeline") else None
        )
        x["settings"] = AnimationSettings.from_dict(x.get("settings", {}))
        return cls(**x)


@dataclass(frozen=True)
class AnimationResult(Serializable):
    request: AnimationRequest
    output_path: str | None = None
    provider: str = "mock"
    cached: bool = False
    warnings: tuple[AnimationWarning, ...] = ()
    failures: tuple[AnimationFailure, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(
            AnimationRequest.from_dict(d["request"]),
            d.get("output_path"),
            d.get("provider", "mock"),
            bool(d.get("cached", False)),
            tuple(AnimationWarning(**w) for w in d.get("warnings", ())),
            tuple(AnimationFailure(**f) for f in d.get("failures", ())),
            d.get("metadata", {}),
        )


@dataclass(frozen=True)
class AnimationManifest(Serializable):
    episode_id: str
    scene_id: str | None
    provider: str
    timeline_path: str
    output_path: str | None
    status: str
    warnings: tuple[AnimationWarning, ...] = ()
    failures: tuple[AnimationFailure, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["episode_id"],
            d.get("scene_id"),
            d.get("provider", "mock"),
            d.get("timeline_path", ""),
            d.get("output_path"),
            d.get("status", "completed"),
            tuple(AnimationWarning(**w) for w in d.get("warnings", ())),
            tuple(AnimationFailure(**f) for f in d.get("failures", ())),
            d.get("metadata", {}),
        )


@dataclass(frozen=True)
class SceneAnimationPackage(Serializable):
    episode_id: str
    scene_id: str
    scene_number: int
    animated_video_path: str
    timeline_path: str
    manifest_path: str
    provider: str
    duration: float
    warnings: tuple[AnimationWarning, ...] = ()
    failures: tuple[AnimationFailure, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["episode_id"],
            d["scene_id"],
            int(d["scene_number"]),
            d["animated_video_path"],
            d["timeline_path"],
            d["manifest_path"],
            d.get("provider", "mock"),
            float(d.get("duration", 0)),
            tuple(AnimationWarning(**w) for w in d.get("warnings", ())),
            tuple(AnimationFailure(**f) for f in d.get("failures", ())),
            d.get("metadata", {}),
        )
