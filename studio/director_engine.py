"""Rule-based director engine for MinikFistik Studio.

The director engine converts storyboard-like inputs into deterministic cinematic
production plans. It intentionally does not call an LLM; all choices are made
with local heuristics and configurable directing style presets.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any, Mapping, Sequence

DIRECTING_STYLES: dict[str, dict[str, Any]] = {
    "educational": {
        "base_duration": 7.0,
        "camera_cycle": ["medium", "close_up", "wide"],
        "movement_cycle": ["locked", "slow_push", "gentle_pan"],
        "emotion_curve": ["curious", "focused", "delighted"],
        "animation_intensity": "moderate",
        "transition_cycle": ["cut", "soft_wipe", "cut"],
        "rhythm": "explain-then-reinforce",
    },
    "calm": {
        "base_duration": 8.5,
        "camera_cycle": ["wide", "medium", "close_up"],
        "movement_cycle": ["locked", "slow_pan", "slow_push"],
        "emotion_curve": ["warm", "thoughtful", "reassuring"],
        "animation_intensity": "gentle",
        "transition_cycle": ["dissolve", "fade", "dissolve"],
        "rhythm": "slow and reflective",
    },
    "funny": {
        "base_duration": 5.0,
        "camera_cycle": ["close_up", "medium", "reaction", "wide"],
        "movement_cycle": ["snap_zoom", "quick_pan", "locked"],
        "emotion_curve": ["playful", "surprised", "amused"],
        "animation_intensity": "bouncy",
        "transition_cycle": ["smash_cut", "cut", "whip_pan"],
        "rhythm": "setup-punchline-reaction",
    },
    "adventure": {
        "base_duration": 6.0,
        "camera_cycle": ["wide", "tracking", "close_up", "over_the_shoulder"],
        "movement_cycle": ["dolly", "truck", "push_in"],
        "emotion_curve": ["eager", "brave", "excited"],
        "animation_intensity": "dynamic",
        "transition_cycle": ["cut", "match_cut", "whip_pan"],
        "rhythm": "discovery-action-payoff",
    },
    "storybook": {
        "base_duration": 7.5,
        "camera_cycle": ["wide", "medium", "illustration_detail"],
        "movement_cycle": ["page_pan", "slow_push", "locked"],
        "emotion_curve": ["wonder", "gentle", "satisfied"],
        "animation_intensity": "storybook",
        "transition_cycle": ["page_turn", "dissolve", "page_turn"],
        "rhythm": "narration-led",
    },
    "pixar inspired": {
        "base_duration": 6.5,
        "camera_cycle": ["wide", "close_up", "medium", "reaction"],
        "movement_cycle": ["motivated_push", "subtle_handheld", "arc"],
        "emotion_curve": ["sincere", "curious", "joyful"],
        "animation_intensity": "expressive",
        "transition_cycle": ["cut", "emotional_match_cut", "dissolve"],
        "rhythm": "emotion-first comedic clarity",
    },
}


@dataclass(slots=True)
class CameraPlan:
    framing: str
    movement: str
    angle: str
    focus_subject: str


@dataclass(slots=True)
class EmotionPlan:
    starting_emotion: str
    ending_emotion: str
    beat: str
    intensity: float


@dataclass(slots=True)
class AnimationPlan:
    intensity: str
    key_actions: list[str] = field(default_factory=list)
    secondary_motion: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TimingPlan:
    duration_seconds: float
    pacing: str
    emphasis_moments: list[float] = field(default_factory=list)


@dataclass(slots=True)
class TransitionPlan:
    transition_in: str
    transition_out: str
    purpose: str


@dataclass(slots=True)
class SceneDirection:
    scene_id: str
    title: str
    speaking_order: list[str]
    camera: CameraPlan
    emotion: EmotionPlan
    animation: AnimationPlan
    timing: TimingPlan
    transition: TransitionPlan
    educational_rhythm: str
    anti_monotony_notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DirectorPlan:
    style: str
    total_duration_seconds: float
    scenes: list[SceneDirection]
    notes: list[str] = field(default_factory=list)


class DirectorEngine:
    """Transforms storyboard data into a deterministic production plan."""

    def __init__(
        self,
        style: str = "educational",
        style_overrides: Mapping[str, Any] | None = None,
    ) -> None:
        self.style = self._normalise_style(style)
        self.config = {**DIRECTING_STYLES[self.style], **dict(style_overrides or {})}

    def direct_storyboard(
        self, storyboard: Mapping[str, Any] | Sequence[Mapping[str, Any]]
    ) -> DirectorPlan:
        scenes = self._extract_scenes(storyboard)
        directed = [
            self.direct_scene(scene, index, len(scenes))
            for index, scene in enumerate(scenes)
        ]
        plan = DirectorPlan(
            style=self.style,
            total_duration_seconds=round(
                sum(scene.timing.duration_seconds for scene in directed), 2
            ),
            scenes=directed,
            notes=[f"Directed with {self.style} rhythm: {self.config['rhythm']}"],
        )
        self.validate(plan)
        return plan

    def direct_scene(
        self, scene: Mapping[str, Any], index: int = 0, total_scenes: int = 1
    ) -> SceneDirection:
        characters = self._characters(scene)
        camera_cycle = self.config["camera_cycle"]
        movement_cycle = self.config["movement_cycle"]
        transition_cycle = self.config["transition_cycle"]
        emotion_curve = self.config["emotion_curve"]
        duration = self._duration(scene, index, total_scenes)
        key_actions = (
            self._list_field(scene, "actions")
            or self._list_field(scene, "beats")
            or ["hold clear learning pose"]
        )

        anti_monotony = []
        if index:
            anti_monotony.append(
                "Vary framing, motion, or transition from the previous scene."
            )
        if len(characters) > 1:
            anti_monotony.append("Alternate speaker focus with reaction cutaways.")

        return SceneDirection(
            scene_id=str(scene.get("id") or scene.get("scene_id") or index + 1),
            title=str(
                scene.get("title") or scene.get("summary") or f"Scene {index + 1}"
            ),
            speaking_order=self._speaking_order(scene, characters),
            camera=CameraPlan(
                framing=camera_cycle[index % len(camera_cycle)],
                movement=movement_cycle[index % len(movement_cycle)],
                angle="eye_level" if index % 3 else "slightly_low",
                focus_subject=(
                    characters[index % len(characters)]
                    if characters
                    else "main subject"
                ),
            ),
            emotion=EmotionPlan(
                starting_emotion=emotion_curve[index % len(emotion_curve)],
                ending_emotion=emotion_curve[(index + 1) % len(emotion_curve)],
                beat=(
                    "question"
                    if index == 0
                    else "reinforcement" if index == total_scenes - 1 else "discovery"
                ),
                intensity=round(
                    min(1.0, 0.45 + (index + 1) / max(total_scenes, 1) * 0.35), 2
                ),
            ),
            animation=AnimationPlan(
                intensity=self.config["animation_intensity"],
                key_actions=key_actions,
                secondary_motion=["eye contact", "small gesture", "breathing motion"],
            ),
            timing=TimingPlan(
                duration_seconds=duration,
                pacing=self._pacing(index, total_scenes),
                emphasis_moments=[round(duration * 0.35, 2), round(duration * 0.72, 2)],
            ),
            transition=TransitionPlan(
                transition_in=(
                    "fade_in"
                    if index == 0
                    else transition_cycle[(index - 1) % len(transition_cycle)]
                ),
                transition_out=(
                    "fade_out"
                    if index == total_scenes - 1
                    else transition_cycle[index % len(transition_cycle)]
                ),
                purpose=(
                    "reset attention"
                    if index and index % 2 == 0
                    else "maintain continuity"
                ),
            ),
            educational_rhythm=self._educational_rhythm(scene, index, total_scenes),
            anti_monotony_notes=anti_monotony,
        )

    def validate(self, plan: DirectorPlan) -> bool:
        if not plan.scenes:
            raise ValueError("DirectorPlan must contain at least one scene.")
        for scene in plan.scenes:
            if scene.timing.duration_seconds <= 0:
                raise ValueError(f"Scene {scene.scene_id} must have positive duration.")
            if not scene.speaking_order:
                raise ValueError(
                    f"Scene {scene.scene_id} must define a speaking order."
                )
        for previous, current in zip(plan.scenes, plan.scenes[1:]):
            if (
                previous.camera.framing == current.camera.framing
                and previous.camera.movement == current.camera.movement
            ):
                raise ValueError("Adjacent scenes are too visually monotonous.")
        return True

    def export_json(self, plan: DirectorPlan, *, indent: int = 2) -> str:
        self.validate(plan)
        return json.dumps(asdict(plan), ensure_ascii=False, indent=indent)

    @staticmethod
    def _normalise_style(style: str) -> str:
        key = style.strip().lower().replace("_", " ").replace("-", " ")
        if key not in DIRECTING_STYLES:
            supported = ", ".join(sorted(DIRECTING_STYLES))
            raise ValueError(
                f"Unsupported directing style '{style}'. Supported styles: {supported}"
            )
        return key

    @staticmethod
    def _extract_scenes(
        storyboard: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    ) -> list[Mapping[str, Any]]:
        if isinstance(storyboard, Mapping):
            scenes = storyboard.get("scenes") or storyboard.get("storyboard") or []
        else:
            scenes = storyboard
        if not scenes:
            raise ValueError("Storyboard must include at least one scene.")
        return [scene for scene in scenes if isinstance(scene, Mapping)]

    @staticmethod
    def _list_field(scene: Mapping[str, Any], key: str) -> list[str]:
        value = scene.get(key, [])
        if isinstance(value, str):
            return [value]
        return [str(item) for item in value] if isinstance(value, Sequence) else []

    def _characters(self, scene: Mapping[str, Any]) -> list[str]:
        return (
            self._list_field(scene, "characters")
            or self._list_field(scene, "speakers")
            or ["Narrator"]
        )

    def _speaking_order(
        self, scene: Mapping[str, Any], characters: list[str]
    ) -> list[str]:
        explicit = self._list_field(scene, "speaking_order")
        if explicit:
            return explicit
        dialogue = scene.get("dialogue", [])
        if isinstance(dialogue, Sequence) and not isinstance(dialogue, str):
            speakers = [
                str(line.get("speaker"))
                for line in dialogue
                if isinstance(line, Mapping) and line.get("speaker")
            ]
            if speakers:
                return speakers
        return characters

    def _duration(
        self, scene: Mapping[str, Any], index: int, total_scenes: int
    ) -> float:
        if scene.get("duration_seconds") is not None:
            return round(float(scene["duration_seconds"]), 2)
        text = " ".join(
            str(scene.get(key, ""))
            for key in ("summary", "description", "learning_goal")
        )
        word_bonus = min(4.0, len(text.split()) * 0.12)
        arc_bonus = 0.8 if index == 0 or index == total_scenes - 1 else 0.0
        return round(float(self.config["base_duration"]) + word_bonus + arc_bonus, 2)

    @staticmethod
    def _pacing(index: int, total_scenes: int) -> str:
        if index == 0:
            return "hook and orient"
        if index == total_scenes - 1:
            return "recap and payoff"
        return "build with varied beats"

    @staticmethod
    def _educational_rhythm(
        scene: Mapping[str, Any], index: int, total_scenes: int
    ) -> str:
        if scene.get("learning_goal"):
            return f"teach: {scene['learning_goal']}"
        if index == 0:
            return "ask a clear guiding question"
        if index == total_scenes - 1:
            return "summarize the concept and invite recall"
        return "introduce one new idea, then show an example"
