from __future__ import annotations
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any
import json

EMOTIONS = {
    "neutral",
    "happy",
    "excited",
    "sad",
    "thinking",
    "surprised",
    "whisper",
    "gentle",
    "curious",
}


def _clean(v: Any) -> Any:
    if is_dataclass(v):
        return {k: _clean(x) for k, x in asdict(v).items()}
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
class ProviderCapabilities(Serializable):
    streaming: bool = False
    emotion: bool = False
    multi_speaker: bool = False
    voice_cloning: bool = False
    speed_control: bool = False
    pitch_control: bool = False
    supported_languages: tuple[str, ...] = ("en",)
    sample_rates: tuple[int, ...] = (22050,)

    @classmethod
    def from_dict(cls, d: dict[str, Any]):
        return cls(
            **{
                **d,
                "supported_languages": tuple(d.get("supported_languages", ("en",))),
                "sample_rates": tuple(d.get("sample_rates", (22050,))),
            }
        )


@dataclass(frozen=True)
class NormalizationSettings(Serializable):
    enabled: bool = True
    peak_target: float = 0.95
    rms_target: float | None = None
    trim_silence: bool = False
    prevent_clipping: bool = True

    @classmethod
    def from_dict(cls, d):
        return cls(**d)


@dataclass(frozen=True)
class MixSettings(Serializable):
    sample_rate: int = 22050
    channels: int = 1
    dialogue_gain: float = 1.0
    music_gain: float = 0.35
    ambience_gain: float = 0.25
    ducking_amount: float = 0.5
    fade_in: float = 0.0
    fade_out: float = 0.0
    normalization: NormalizationSettings = field(default_factory=NormalizationSettings)

    @classmethod
    def from_dict(cls, d):
        dd = dict(d)
        dd["normalization"] = NormalizationSettings.from_dict(
            dd.get("normalization", {})
        )
        return cls(**dd)


@dataclass(frozen=True)
class AudioRequest(Serializable):
    text: str
    speaker: str = "narrator"
    voice: str | None = None
    emotion: str = "neutral"
    language: str = "en"
    speed: float = 1.0
    pitch: float = 1.0
    sample_rate: int = 22050
    reference_audio_path: str | None = None
    pause_before: float = 0.0
    pause_after: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)
    provider_config: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(**dict(d))


@dataclass(frozen=True)
class AudioClip(Serializable):
    clip_id: str
    path: str
    duration: float
    sample_rate: int
    channels: int = 1
    kind: str = "dialogue"
    speaker: str | None = None
    start: float = 0.0
    end: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(**d)


@dataclass(frozen=True)
class AudioResult(Serializable):
    request: AudioRequest
    clip: AudioClip | None = None
    cached: bool = False
    warnings: tuple[str, ...] = ()
    provider: str = "mock"
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(
            AudioRequest.from_dict(d["request"]),
            AudioClip.from_dict(d["clip"]) if d.get("clip") else None,
            bool(d.get("cached", False)),
            tuple(d.get("warnings", ())),
            d.get("provider", "mock"),
            d.get("metadata", {}),
        )


@dataclass(frozen=True)
class SceneAudioPackage(Serializable):
    episode_id: str
    scene_number: int
    timeline_path: str
    scene_wav_path: str
    clips: tuple[AudioClip, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    duration: float = 0.0

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["episode_id"],
            int(d["scene_number"]),
            d["timeline_path"],
            d["scene_wav_path"],
            tuple(AudioClip.from_dict(x) for x in d.get("clips", ())),
            tuple(d.get("warnings", ())),
            tuple(d.get("errors", ())),
            float(d.get("duration", 0)),
        )


@dataclass(frozen=True)
class EpisodeAudioPackage(Serializable):
    episode_id: str
    episode_wav_path: str
    timeline_path: str
    manifest_path: str
    scenes: tuple[SceneAudioPackage, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    duration: float = 0.0

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["episode_id"],
            d["episode_wav_path"],
            d["timeline_path"],
            d["manifest_path"],
            tuple(SceneAudioPackage.from_dict(x) for x in d.get("scenes", ())),
            tuple(d.get("warnings", ())),
            tuple(d.get("errors", ())),
            float(d.get("duration", 0)),
        )
