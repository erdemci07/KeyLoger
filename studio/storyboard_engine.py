"""Canonical storyboard data structures and engine utilities.

The storyboard engine is intentionally deterministic: it does not call AI
models and it does not create prompts.  It owns construction, validation,
ordering, duration estimation, and JSON serialization of storyboard objects
that can be consumed by planner, prompt, asset, and rendering layers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from typing import Any, Iterable, Mapping, Optional

SCHEMA_VERSION = "1.0"

SUPPORTED_LEARNING_GOALS = {
    "colors",
    "numbers",
    "letters",
    "animals",
    "friendship",
    "sharing",
    "kindness",
    "hygiene",
    "traffic rules",
    "nature",
    "math",
    "science",
}
SUPPORTED_EMOTIONS = {
    "happy",
    "excited",
    "curious",
    "surprised",
    "calm",
    "thinking",
    "celebrating",
}
SUPPORTED_TRANSITIONS = {"cut", "fade", "crossfade", "zoom", "slide"}


@dataclass(slots=True)
class SceneDialogue:
    speaker: str
    text: str
    emotion: str = "happy"
    pause_after: float = 0.0
    priority: int = 0


@dataclass(slots=True)
class SceneAction:
    actor: str
    description: str
    movement: str = ""
    interaction: str = ""
    duration: float = 0.0


@dataclass(slots=True)
class SceneCamera:
    shot: str
    movement: str = "static"
    focus: str = "scene"
    framing: str = "medium"


@dataclass(slots=True)
class SceneTransition:
    type: str = "cut"
    duration: float = 0.0


@dataclass(slots=True)
class SceneTiming:
    expected_seconds: float
    minimum_seconds: float
    maximum_seconds: float


@dataclass(slots=True)
class SceneLearningGoal:
    category: str
    objective: str = ""


@dataclass(slots=True)
class SceneEmotion:
    primary: str = "happy"
    secondary: Optional[str] = None
    intensity: float = 1.0


@dataclass(slots=True)
class SceneMetadata:
    tags: list[str] = field(default_factory=list)
    planner_notes: str = ""
    asset_refs: dict[str, Any] = field(default_factory=dict)
    custom: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class StoryboardScene:
    scene_number: int
    title: str
    summary: str
    purpose: str
    characters: list[str]
    location: str
    environment: str
    time_of_day: str
    weather: str
    learning_goal: SceneLearningGoal
    emotion: SceneEmotion
    camera: SceneCamera
    actions: list[SceneAction] = field(default_factory=list)
    dialogues: list[SceneDialogue] = field(default_factory=list)
    transition: SceneTransition = field(default_factory=SceneTransition)
    timing: SceneTiming = field(default_factory=lambda: SceneTiming(0.0, 0.0, 0.0))
    metadata: SceneMetadata = field(default_factory=SceneMetadata)


@dataclass(slots=True)
class Storyboard:
    episode_id: str
    title: str
    topic: str
    target_age: str
    language: str
    estimated_duration: float
    scene_count: int
    created_at: str
    version: str
    scenes: list[StoryboardScene] = field(default_factory=list)


class StoryboardEngine:
    """Thread-safe manager for canonical storyboard objects."""

    def __init__(
        self,
        character_engine: Any = None,
        planner: Any = None,
        prompt_engine: Any = None,
        asset_manager: Any = None,
        schema_version: str = SCHEMA_VERSION,
    ) -> None:
        self.character_engine = character_engine
        self.planner = planner
        self.prompt_engine = prompt_engine
        self.asset_manager = asset_manager
        self.schema_version = schema_version
        self._lock = threading.RLock()

    def create_storyboard(
        self,
        episode_id: str,
        title: str,
        topic: str,
        target_age: str,
        language: str = "en",
        scenes: Optional[Iterable[StoryboardScene]] = None,
    ) -> Storyboard:
        with self._lock:
            scene_list = list(scenes or [])
            self._renumber(scene_list)
            return Storyboard(
                episode_id=episode_id,
                title=title,
                topic=topic,
                target_age=target_age,
                language=language,
                estimated_duration=self.estimate_duration(scene_list),
                scene_count=len(scene_list),
                created_at=datetime.now(timezone.utc).isoformat(),
                version=self.schema_version,
                scenes=scene_list,
            )

    def create_scene(
        self,
        scene_number: int,
        title: str,
        summary: str,
        purpose: str,
        characters: Iterable[str],
        location: str,
        environment: str,
        time_of_day: str,
        weather: str,
        learning_goal: SceneLearningGoal | Mapping[str, Any],
        emotion: SceneEmotion | Mapping[str, Any],
        camera: SceneCamera | Mapping[str, Any],
        actions: Optional[Iterable[SceneAction | Mapping[str, Any]]] = None,
        dialogues: Optional[Iterable[SceneDialogue | Mapping[str, Any]]] = None,
        transition: SceneTransition | Mapping[str, Any] | None = None,
        timing: SceneTiming | Mapping[str, Any] | None = None,
        metadata: SceneMetadata | Mapping[str, Any] | None = None,
    ) -> StoryboardScene:
        with self._lock:
            return StoryboardScene(
                scene_number=scene_number,
                title=title,
                summary=summary,
                purpose=purpose,
                characters=list(characters),
                location=location,
                environment=environment,
                time_of_day=time_of_day,
                weather=weather,
                learning_goal=self._coerce(SceneLearningGoal, learning_goal),
                emotion=self._coerce(SceneEmotion, emotion),
                camera=self._coerce(SceneCamera, camera),
                actions=[self._coerce(SceneAction, a) for a in (actions or [])],
                dialogues=[self._coerce(SceneDialogue, d) for d in (dialogues or [])],
                transition=self._coerce(
                    SceneTransition, transition or SceneTransition()
                ),
                timing=self._coerce(SceneTiming, timing or SceneTiming(0.0, 0.0, 0.0)),
                metadata=self._coerce(SceneMetadata, metadata or SceneMetadata()),
            )

    def add_scene(self, storyboard: Storyboard, scene: StoryboardScene) -> Storyboard:
        with self._lock:
            storyboard.scenes.append(scene)
            self._refresh(storyboard)
            return storyboard

    def remove_scene(
        self, storyboard: Storyboard, scene_number: int
    ) -> StoryboardScene:
        with self._lock:
            for i, scene in enumerate(storyboard.scenes):
                if scene.scene_number == scene_number:
                    removed = storyboard.scenes.pop(i)
                    self._refresh(storyboard)
                    return removed
            raise ValueError(f"Scene {scene_number} does not exist")

    def insert_scene(
        self, storyboard: Storyboard, index: int, scene: StoryboardScene
    ) -> Storyboard:
        with self._lock:
            storyboard.scenes.insert(index, scene)
            self._refresh(storyboard)
            return storyboard

    def reorder_scene(
        self, storyboard: Storyboard, from_index: int, to_index: int
    ) -> Storyboard:
        with self._lock:
            scene = storyboard.scenes.pop(from_index)
            storyboard.scenes.insert(to_index, scene)
            self._refresh(storyboard)
            return storyboard

    def validate_storyboard(self, storyboard: Storyboard) -> list[str]:
        with self._lock:
            errors: list[str] = []
            nums = [s.scene_number for s in storyboard.scenes]
            if len(nums) != len(set(nums)):
                errors.append("Scene numbers must be unique")
            for scene in storyboard.scenes:
                prefix = f"Scene {scene.scene_number}"
                if not scene.title.strip():
                    errors.append(f"{prefix} title is required")
                if not scene.summary.strip():
                    errors.append(f"{prefix} summary is required")
                if scene.learning_goal is None:
                    errors.append(f"{prefix} learning goal is required")
                elif scene.learning_goal.category not in SUPPORTED_LEARNING_GOALS:
                    errors.append(f"{prefix} learning goal is unsupported")
                if scene.camera is None:
                    errors.append(f"{prefix} camera is required")
                if scene.timing is None:
                    errors.append(f"{prefix} timing is required")
                elif not (
                    scene.timing.minimum_seconds
                    <= scene.timing.expected_seconds
                    <= scene.timing.maximum_seconds
                ):
                    errors.append(
                        f"{prefix} timing must satisfy min <= expected <= max"
                    )
                if scene.emotion and scene.emotion.primary not in SUPPORTED_EMOTIONS:
                    errors.append(f"{prefix} emotion is unsupported")
                if (
                    scene.transition
                    and scene.transition.type not in SUPPORTED_TRANSITIONS
                ):
                    errors.append(f"{prefix} transition is unsupported")
                for dialogue in scene.dialogues:
                    if not dialogue.text.strip():
                        errors.append(f"{prefix} contains empty dialogue")
                    if dialogue.emotion not in SUPPORTED_EMOTIONS:
                        errors.append(f"{prefix} dialogue emotion is unsupported")
                for character in scene.characters:
                    if not self._character_exists(character):
                        errors.append(f"{prefix} character does not exist: {character}")
            return errors

    def estimate_duration(
        self, storyboard_or_scenes: Storyboard | Iterable[StoryboardScene]
    ) -> float:
        scenes = (
            storyboard_or_scenes.scenes
            if isinstance(storyboard_or_scenes, Storyboard)
            else storyboard_or_scenes
        )
        return float(sum(scene.timing.expected_seconds for scene in scenes))

    def export_json(
        self, storyboard: Storyboard, path: str | Path = "storyboard.json"
    ) -> Path:
        with self._lock:
            self._refresh(storyboard)
            output = Path(path)
            output.write_text(
                json.dumps(asdict(storyboard), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            return output

    def import_json(self, path: str | Path = "storyboard.json") -> Storyboard:
        with self._lock:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            scenes = [self._scene_from_dict(item) for item in data.get("scenes", [])]
            storyboard = Storyboard(**{**data, "scenes": scenes})
            self._refresh(storyboard)
            return storyboard

    def _refresh(self, storyboard: Storyboard) -> None:
        self._renumber(storyboard.scenes)
        storyboard.scene_count = len(storyboard.scenes)
        storyboard.estimated_duration = self.estimate_duration(storyboard)

    @staticmethod
    def _renumber(scenes: list[StoryboardScene]) -> None:
        for index, scene in enumerate(scenes, start=1):
            scene.scene_number = index

    @staticmethod
    def _coerce(cls: type, value: Any) -> Any:
        if isinstance(value, cls):
            return value
        if isinstance(value, Mapping):
            return cls(**value)
        if is_dataclass(value):
            return value
        raise TypeError(f"Cannot convert {type(value)!r} to {cls.__name__}")

    def _scene_from_dict(self, data: Mapping[str, Any]) -> StoryboardScene:
        return self.create_scene(**data)

    def _character_exists(self, name: str) -> bool:
        engine = self.character_engine
        if engine is None:
            return True
        for method_name in ("character_exists", "has_character", "exists"):
            method = getattr(engine, method_name, None)
            if callable(method):
                return bool(method(name))
        characters = getattr(engine, "characters", None)
        if isinstance(characters, Mapping):
            return name in characters
        if characters is not None:
            return name in characters
        return True
