"""Production prompt composition for MinikFistik Studio.

PromptEngine is the single source of truth for assembling prompts.  Reusable
fragments live under ``assets/prompts`` and are cached with mtime based reloads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import threading
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class CameraSettings:
    shot: str = "medium shot"
    movement: str = "static"


@dataclass(frozen=True)
class AnimationSettings:
    actions: Sequence[str] = field(default_factory=lambda: ("talking",))
    description: str = ""


@dataclass(frozen=True)
class LightingSettings:
    mood: str = "soft light"


@dataclass(frozen=True)
class EnvironmentSettings:
    name: str = "classroom"
    description: str = ""


@dataclass(frozen=True)
class EducationalGoal:
    name: str
    description: str = ""


@dataclass(frozen=True)
class PromptContext:
    episode_id: str
    scene_number: int
    topic: str
    scene_title: str
    scene_description: str
    educational_goal: str | EducationalGoal
    age_group: str
    emotion: str
    camera: str | CameraSettings | Mapping[str, Any]
    environment: str | EnvironmentSettings | Mapping[str, Any]
    characters: Sequence[Any]
    style: str
    duration: float
    fps: int
    language: str
    animation: str | AnimationSettings | Mapping[str, Any] = "talking"
    lighting: str | LightingSettings | Mapping[str, Any] = "soft light"


@dataclass(frozen=True)
class PromptPackage:
    positive_prompt: str
    negative_prompt: str
    camera_prompt: str
    motion_prompt: str
    style_prompt: str
    lighting_prompt: str
    environment_prompt: str
    consistency_prompt: str
    full_positive_prompt: str
    full_negative_prompt: str


class PromptEngine:
    """Build validated prompt packages from context and file fragments."""

    _INVALID = re.compile(r"[^\w\s,.;:!?'\-()\[\]/&%+\n]", re.UNICODE)
    _SPACE = re.compile(r"\s+")

    def __init__(
        self, fragments_root: str | Path | None = None, character_engine: Any = None
    ) -> None:
        self.fragments_root = Path(fragments_root or Path.cwd() / "assets" / "prompts")
        self.character_engine = character_engine
        self._lock = threading.RLock()
        self._cache: dict[Path, tuple[tuple[int, int], str]] = {}

    def build(self, context: PromptContext) -> PromptPackage:
        with self._lock:
            positive = self.build_positive(context)
            negative = self.build_negative(context)
            camera = self.build_camera_prompt(context)
            motion = self.build_motion_prompt(context)
            style = self.build_style_prompt(context)
            lighting = self.build_lighting_prompt(context)
            environment = self.build_environment_prompt(context)
            consistency = self.build_consistency_prompt(context)
            full_positive = self.combine(positive)
            full_negative = self.combine(negative)
            package = PromptPackage(
                positive,
                negative,
                camera,
                motion,
                style,
                lighting,
                environment,
                consistency,
                full_positive,
                full_negative,
            )
            self.validate(package)
            return package

    def build_positive(self, context: PromptContext) -> str:
        parts = [
            self.build_character_prompt(context),
            self.build_environment_prompt(context),
            self._render_fragment("positive", "educational_action", context),
            self._render_fragment("positive", "emotion", context),
            self.build_motion_prompt(context),
            self.build_camera_prompt(context),
            self.build_lighting_prompt(context),
            self.build_style_prompt(context),
            self.build_consistency_prompt(context),
        ]
        return self.combine(*parts)

    def build_negative(self, context: PromptContext) -> str:
        return self.combine(self._fragment("negative", "default"))

    def build_character_prompt(self, context: PromptContext) -> str:
        if self.character_engine and hasattr(self.character_engine, "build_prompt"):
            return self._clean(
                str(self.character_engine.build_prompt(context.characters))
            )
        prompts: list[str] = []
        for character in context.characters:
            if hasattr(character, "prompt"):
                prompts.append(str(character.prompt))
            elif isinstance(character, Mapping):
                prompts.append(
                    str(character.get("prompt") or character.get("name") or "")
                )
            else:
                prompts.append(str(character))
        return self.combine(*prompts)

    def build_environment_prompt(self, context: PromptContext) -> str:
        env = self._environment(context.environment)
        return self.combine(
            self._fragment("environment", env.name, required=False),
            env.description,
            context.scene_description,
        )

    def build_camera_prompt(self, context: PromptContext) -> str:
        camera = self._camera(context.camera)
        return self.combine(
            self._fragment("camera", camera.shot),
            self._fragment("camera", camera.movement),
        )

    def build_motion_prompt(self, context: PromptContext) -> str:
        animation = self._animation(context.animation)
        return self.combine(
            *(self._fragment("motion", action) for action in animation.actions),
            animation.description,
        )

    def build_style_prompt(self, context: PromptContext) -> str:
        return self._fragment("styles", context.style)

    def build_lighting_prompt(self, context: PromptContext) -> str:
        return self._fragment("lighting", self._lighting(context.lighting).mood)

    def build_consistency_prompt(self, context: PromptContext) -> str:
        return self._fragment("consistency", "default")

    def combine(self, *sections: str) -> str:
        seen: set[str] = set()
        cleaned: list[str] = []
        for section in sections:
            text = self._clean(section)
            if text and text.lower() not in seen:
                seen.add(text.lower())
                cleaned.append(text)
        return ", ".join(cleaned)

    def validate(self, prompt: PromptPackage | str) -> None:
        values = (
            prompt.__dict__.values() if isinstance(prompt, PromptPackage) else (prompt,)
        )
        for value in values:
            if not value or not str(value).strip():
                raise ValueError("Prompt sections must not be empty")
            if ",," in value:
                raise ValueError("Prompt contains repeated commas")
            if self._INVALID.search(value):
                raise ValueError("Prompt contains invalid characters")
            parts = [p.strip().lower() for p in value.split(",") if p.strip()]
            if len(parts) != len(set(parts)):
                raise ValueError("Prompt contains duplicated sections")

    def _fragment(self, category: str, name: str, required: bool = True) -> str:
        path = self.fragments_root / category / f"{self._key(name)}.txt"
        if not path.exists():
            if required:
                raise FileNotFoundError(f"Missing prompt fragment: {path}")
            return ""
        stat = path.stat()
        cached = self._cache.get(path)
        if cached and cached[0] == (stat.st_mtime_ns, stat.st_size):
            return cached[1]
        text = path.read_text(encoding="utf-8").strip()
        self._cache[path] = ((stat.st_mtime_ns, stat.st_size), text)
        return text

    def _render_fragment(self, category: str, name: str, context: PromptContext) -> str:
        goal = (
            context.educational_goal.name
            if isinstance(context.educational_goal, EducationalGoal)
            else context.educational_goal
        )
        return self._fragment(category, name).format(
            **{**context.__dict__, "educational_goal": goal}
        )

    def _clean(self, text: str) -> str:
        text = text.replace("\r", " ").replace("\n", ", ")
        text = re.sub(r",\s*,+", ",", text)
        text = self._SPACE.sub(" ", text).strip(" ,")
        return text

    @staticmethod
    def _key(name: str) -> str:
        return str(name).strip().lower().replace(" ", "_").replace("-", "_")

    def _camera(
        self, value: str | CameraSettings | Mapping[str, Any]
    ) -> CameraSettings:
        if isinstance(value, CameraSettings):
            return value
        if isinstance(value, Mapping):
            return CameraSettings(
                value.get("shot", "medium shot"), value.get("movement", "static")
            )
        return CameraSettings(str(value), "static")

    def _animation(
        self, value: str | AnimationSettings | Mapping[str, Any]
    ) -> AnimationSettings:
        if isinstance(value, AnimationSettings):
            return value
        if isinstance(value, Mapping):
            return AnimationSettings(
                tuple(value.get("actions", ("talking",))), value.get("description", "")
            )
        return AnimationSettings((str(value),), "")

    def _lighting(
        self, value: str | LightingSettings | Mapping[str, Any]
    ) -> LightingSettings:
        if isinstance(value, LightingSettings):
            return value
        if isinstance(value, Mapping):
            return LightingSettings(value.get("mood", "soft light"))
        return LightingSettings(str(value))

    def _environment(
        self, value: str | EnvironmentSettings | Mapping[str, Any]
    ) -> EnvironmentSettings:
        if isinstance(value, EnvironmentSettings):
            return value
        if isinstance(value, Mapping):
            return EnvironmentSettings(
                value.get("name", "classroom"), value.get("description", "")
            )
        return EnvironmentSettings(str(value), "")
