"""Dataclasses used by the provider-independent Memory Engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional

VALID_LEVELS = {"Beginner", "Intermediate", "Advanced"}


def utc_now_iso() -> str:
    """Return a stable UTC timestamp for persisted memory records."""
    return datetime.now(timezone.utc).isoformat()


def _list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, (tuple, set)):
        return list(value)
    return [value]


@dataclass
class DialogueMemory:
    text: str
    character: Optional[str] = None
    scene_id: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | str) -> "DialogueMemory":
        if isinstance(data, str):
            return cls(text=data)
        return cls(
            text=str(data.get("text", "")),
            character=data.get("character"),
            scene_id=data.get("scene_id"),
        )


@dataclass
class LearningMemory:
    goals: List[str] = field(default_factory=list)
    level: str = "Beginner"

    def __post_init__(self) -> None:
        if self.level not in VALID_LEVELS:
            self.level = "Beginner"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LearningMemory":
        return cls(
            goals=[str(item) for item in _list(data.get("goals"))],
            level=str(data.get("level", "Beginner")),
        )


@dataclass
class CharacterMemory:
    name: str
    appearances: int = 1
    dialogue_count: int = 0
    screen_time: float = 0.0

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | str) -> "CharacterMemory":
        if isinstance(data, str):
            return cls(name=data)
        return cls(
            name=str(data.get("name", "")),
            appearances=int(data.get("appearances", 1)),
            dialogue_count=int(data.get("dialogue_count", 0)),
            screen_time=float(data.get("screen_time", 0.0)),
        )


@dataclass
class EnvironmentMemory:
    name: str
    usage_count: int = 1
    duration: float = 0.0

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | str) -> "EnvironmentMemory":
        if isinstance(data, str):
            return cls(name=data)
        return cls(
            name=str(data.get("name", "")),
            usage_count=int(data.get("usage_count", 1)),
            duration=float(data.get("duration", 0.0)),
        )


@dataclass
class CameraMemory:
    shot_type: str
    usage_count: int = 1

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | str) -> "CameraMemory":
        if isinstance(data, str):
            return cls(shot_type=data)
        return cls(
            shot_type=str(data.get("shot_type", data.get("name", ""))),
            usage_count=int(data.get("usage_count", 1)),
        )


@dataclass
class VocabularyMemory:
    words: List[str] = field(default_factory=list)
    level: str = "Beginner"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | List[str]) -> "VocabularyMemory":
        if isinstance(data, list):
            return cls(words=[str(item) for item in data])
        return cls(
            words=[str(item) for item in _list(data.get("words"))],
            level=str(data.get("level", "Beginner")),
        )


@dataclass
class SceneMemory:
    scene_id: str
    summary: str = ""
    dialogues: List[DialogueMemory] = field(default_factory=list)
    environment: Optional[EnvironmentMemory] = None
    camera: Optional[CameraMemory] = None
    animations: List[str] = field(default_factory=list)
    duration: float = 0.0

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SceneMemory":
        environment = data.get("environment")
        camera = data.get("camera")
        return cls(
            scene_id=str(data.get("scene_id", data.get("id", ""))),
            summary=str(data.get("summary", "")),
            dialogues=[
                DialogueMemory.from_dict(item) for item in _list(data.get("dialogues"))
            ],
            environment=(
                EnvironmentMemory.from_dict(environment) if environment else None
            ),
            camera=CameraMemory.from_dict(camera) if camera else None,
            animations=[str(item) for item in _list(data.get("animations"))],
            duration=float(data.get("duration", 0.0)),
        )


@dataclass
class EpisodeMemory:
    episode_id: str
    topic: str
    date: str = field(default_factory=utc_now_iso)
    characters: List[CharacterMemory] = field(default_factory=list)
    learning: LearningMemory = field(default_factory=LearningMemory)
    storyboard_summary: str = ""
    vocabulary: VocabularyMemory = field(default_factory=VocabularyMemory)
    environments: List[EnvironmentMemory] = field(default_factory=list)
    cameras: List[CameraMemory] = field(default_factory=list)
    animations_used: List[str] = field(default_factory=list)
    duration: float = 0.0
    scenes: List[SceneMemory] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | "EpisodeMemory") -> "EpisodeMemory":
        if isinstance(data, EpisodeMemory):
            return data
        return cls(
            episode_id=str(data.get("episode_id", "")),
            topic=str(data.get("topic", "")),
            date=str(data.get("date", utc_now_iso())),
            characters=[
                CharacterMemory.from_dict(item)
                for item in _list(data.get("characters"))
            ],
            learning=LearningMemory.from_dict(
                data.get("learning", {"goals": data.get("learning_goals", [])})
            ),
            storyboard_summary=str(data.get("storyboard_summary", "")),
            vocabulary=VocabularyMemory.from_dict(
                data.get("vocabulary", data.get("vocabulary_introduced", []))
            ),
            environments=[
                EnvironmentMemory.from_dict(item)
                for item in _list(
                    data.get("environments", data.get("environment_usage"))
                )
            ],
            cameras=[
                CameraMemory.from_dict(item)
                for item in _list(data.get("cameras", data.get("camera_usage")))
            ],
            animations_used=[str(item) for item in _list(data.get("animations_used"))],
            duration=float(data.get("duration", 0.0)),
            scenes=[SceneMemory.from_dict(item) for item in _list(data.get("scenes"))],
        )


@dataclass
class StatisticsMemory:
    topic_frequency: Dict[str, int] = field(default_factory=dict)
    learning_goal_frequency: Dict[str, int] = field(default_factory=dict)
    environment_frequency: Dict[str, int] = field(default_factory=dict)
    character_frequency: Dict[str, int] = field(default_factory=dict)
    camera_frequency: Dict[str, int] = field(default_factory=dict)
    dialogue_repetition_percent: float = 0.0
    vocabulary_growth: int = 0
    average_episode_duration: float = 0.0
    average_scene_duration: float = 0.0
    most_used_environment: Optional[str] = None
    most_used_character: Optional[str] = None
    most_used_camera: Optional[str] = None
    least_used_topic: Optional[str] = None
    episode_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
