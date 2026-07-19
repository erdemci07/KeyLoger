"""Scene production data composer for MinikFistik Studio.

The SceneComposer converts storyboard scenes, director plans, and character
information into serializable scene packages that downstream render scheduling
or video systems can consume. It deliberately does not call WorkflowEngine and
never renders videos.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Mapping, Sequence
import json

CAMERA_SHOTS = {"wide", "medium", "close"}
CAMERA_MOVEMENTS = {"tracking", "zoom", "pan", "tilt", "focus", "static"}
ANIMATION_ACTIONS = {
    "walking",
    "running",
    "talking",
    "jumping",
    "smiling",
    "waving",
    "pointing",
    "blinking",
}
FACINGS = {"left", "right", "front", "back", "camera"}


@dataclass(frozen=True)
class CharacterPlacement:
    character_id: str
    position: tuple[float, float] = (0.5, 0.5)
    scale: float = 1.0
    facing: str = "camera"
    visibility: bool = True
    priority: int = 0


@dataclass(frozen=True)
class SceneAssets:
    background: str | None = None
    props: tuple[str, ...] = ()
    character_assets: dict[str, str] = field(default_factory=dict)
    overlays: tuple[str, ...] = ()


@dataclass(frozen=True)
class CameraInstruction:
    shot: str = "medium"
    movement: str = "static"
    focus: str | None = None
    zoom: float = 1.0
    pan: float = 0.0
    tilt: float = 0.0
    duration: float | None = None


@dataclass(frozen=True)
class AnimationInstruction:
    character_id: str
    action: str = "talking"
    start: float = 0.0
    duration: float = 1.0
    intensity: float = 1.0
    loop: bool = False


@dataclass(frozen=True)
class DialogueInstruction:
    speaker: str
    text: str
    start: float
    end: float
    emotion: str = "neutral"
    order: int = 0


@dataclass(frozen=True)
class AudioInstruction:
    speaker_order: tuple[str, ...] = ()
    emotions: dict[str, str] = field(default_factory=dict)
    background_ambience: str | None = None
    music_layer: str | None = None
    pause_timing: tuple[float, ...] = ()


@dataclass(frozen=True)
class RenderInstruction:
    resolution: tuple[int, int] = (1920, 1080)
    fps: int = 24
    duration: float = 1.0
    workflow_settings: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SceneStatistics:
    character_count: int = 0
    dialogue_count: int = 0
    animation_count: int = 0
    estimated_duration: float = 0.0
    asset_count: int = 0


@dataclass(frozen=True)
class ScenePackage:
    episode_id: str
    scene_number: int
    storyboard_scene: dict[str, Any]
    director_plan: dict[str, Any]
    camera: CameraInstruction
    animation: tuple[AnimationInstruction, ...]
    characters: tuple[CharacterPlacement, ...]
    dialogues: tuple[DialogueInstruction, ...]
    audio: AudioInstruction
    render: RenderInstruction
    prompt_context: dict[str, Any] = field(default_factory=dict)
    estimated_duration: float = 1.0
    assets: SceneAssets = field(default_factory=SceneAssets)
    statistics: SceneStatistics = field(default_factory=SceneStatistics)


class SceneComposer:
    """Builds validated ScenePackage objects from planning engine outputs."""

    def __init__(
        self,
        planner: Any = None,
        storyboard_engine: Any = None,
        director_engine: Any = None,
        character_engine: Any = None,
        prompt_engine: Any = None,
        video_engine: Any = None,
        default_resolution: tuple[int, int] = (1920, 1080),
        default_fps: int = 24,
    ) -> None:
        self.planner = planner
        self.storyboard_engine = storyboard_engine
        self.director_engine = director_engine
        self.character_engine = character_engine
        self.prompt_engine = prompt_engine
        self.video_engine = video_engine
        self.default_resolution = default_resolution
        self.default_fps = default_fps
        self._lock = RLock()

    def compose_scene(
        self,
        episode_id: str,
        scene_number: int,
        storyboard_scene: Mapping[str, Any] | Any,
        director_plan: Mapping[str, Any] | Any | None = None,
        characters: Sequence[Mapping[str, Any] | Any] | Mapping[str, Any] | None = None,
        prompt_context: Mapping[str, Any] | None = None,
    ) -> ScenePackage:
        with self._lock:
            scene = _to_dict(storyboard_scene)
            plan = _to_dict(director_plan or {})
            character_items = self._normalise_characters(characters, scene, plan)
            duration = self.estimate_duration(scene, plan)
            placements = tuple(
                self._build_placement(c, i, len(character_items), plan)
                for i, c in enumerate(character_items)
            )
            dialogues = self._build_dialogues(scene, plan, duration)
            camera = self._build_camera(scene, plan, duration)
            animation = self._build_animation(
                placements, dialogues, scene, plan, duration
            )
            audio = self._build_audio(dialogues, scene, plan)
            render = self._build_render(scene, plan, duration)
            assets = self._build_assets(character_items, scene, plan)
            stats = SceneStatistics(
                character_count=len(placements),
                dialogue_count=len(dialogues),
                animation_count=len(animation),
                estimated_duration=duration,
                asset_count=len(assets.props)
                + len(assets.overlays)
                + len(assets.character_assets)
                + (1 if assets.background else 0),
            )
            package = ScenePackage(
                episode_id=episode_id,
                scene_number=scene_number,
                storyboard_scene=scene,
                director_plan=plan,
                camera=camera,
                animation=animation,
                characters=placements,
                dialogues=dialogues,
                audio=audio,
                render=render,
                prompt_context=dict(
                    prompt_context or self._prompt_context(scene, plan)
                ),
                estimated_duration=duration,
                assets=assets,
                statistics=stats,
            )
            self.validate_scene(package)
            return package

    def compose_episode(
        self,
        episode_id: str,
        storyboard: Sequence[Any] | Mapping[str, Any],
        director_plan: Any = None,
        characters: Any = None,
    ) -> list[ScenePackage]:
        scenes = (
            storyboard.get("scenes", [])
            if isinstance(storyboard, Mapping)
            else storyboard
        )
        plan_map = _to_dict(director_plan or {})
        packages = []
        for idx, scene in enumerate(scenes, start=1):
            scene_plan = plan_map.get(
                str(idx),
                plan_map.get(
                    idx,
                    (
                        plan_map.get("scenes", [{}] * len(scenes))[idx - 1]
                        if isinstance(plan_map.get("scenes"), list)
                        and idx <= len(plan_map["scenes"])
                        else plan_map
                    ),
                ),
            )
            packages.append(
                self.compose_scene(episode_id, idx, scene, scene_plan, characters)
            )
        return packages

    def validate_scene(self, package: ScenePackage) -> bool:
        if not package.camera:
            raise ValueError("Every scene must have camera instructions")
        if not package.characters and _extract_character_refs(package.storyboard_scene):
            raise ValueError("Every referenced character must have placement")
        for placement in package.characters:
            if placement.scale <= 0 or placement.facing not in FACINGS:
                raise ValueError(f"Invalid placement for {placement.character_id}")
        for dialogue in package.dialogues:
            if (
                dialogue.start < 0
                or dialogue.end <= dialogue.start
                or dialogue.end > package.render.duration + 0.001
            ):
                raise ValueError("Dialogue timing must fit scene duration")
        width, height = package.render.resolution
        if (
            width <= 0
            or height <= 0
            or package.render.fps <= 0
            or package.render.duration <= 0
        ):
            raise ValueError("Render settings are invalid")
        return True

    def estimate_duration(
        self,
        storyboard_scene: Mapping[str, Any] | Any,
        director_plan: Mapping[str, Any] | Any | None = None,
    ) -> float:
        scene, plan = _to_dict(storyboard_scene), _to_dict(director_plan or {})
        explicit = (
            plan.get("duration")
            or scene.get("duration")
            or scene.get("estimated_duration")
        )
        if explicit:
            return max(1.0, float(explicit))
        dialogue_texts = [d.get("text", "") for d in _dialogue_source(scene, plan)]
        words = sum(len(str(text).split()) for text in dialogue_texts)
        pauses = max(0, len(dialogue_texts) - 1) * 0.35
        return round(max(3.0, words / 2.6 + pauses + 1.0), 2)

    def export_json(self, package: ScenePackage, path: str | Path | None = None) -> str:
        payload = json.dumps(
            _serialise(package), ensure_ascii=False, indent=2, sort_keys=True
        )
        if path is not None:
            Path(path).write_text(payload, encoding="utf-8")
        return payload

    def import_json(self, source: str | Path) -> ScenePackage:
        if isinstance(source, Path):
            text = source.read_text(encoding="utf-8")
        else:
            raw = str(source)
            text = (
                Path(raw).read_text(encoding="utf-8")
                if raw.strip().endswith(".json") and Path(raw).exists()
                else raw
            )
        return _package_from_dict(json.loads(text))

    def _normalise_characters(
        self, characters: Any, scene: dict[str, Any], plan: dict[str, Any]
    ) -> list[dict[str, Any]]:
        if characters is None:
            characters = (
                scene.get("characters")
                or plan.get("characters")
                or _extract_character_refs(scene)
            )
        if isinstance(characters, Mapping):
            iterable = (
                characters.values()
                if not ("id" in characters or "name" in characters)
                else [characters]
            )
        else:
            iterable = characters or []
        return [_to_dict(c) if not isinstance(c, str) else {"id": c} for c in iterable]

    def _build_placement(
        self, character: dict[str, Any], index: int, total: int, plan: dict[str, Any]
    ) -> CharacterPlacement:
        cid = str(
            character.get("id")
            or character.get("character_id")
            or character.get("name")
            or f"character_{index + 1}"
        )
        placements = _to_dict(plan.get("placements", {}))
        override = _to_dict(placements.get(cid, character.get("placement", {})))
        x = override.get(
            "x", override.get("position", [((index + 1) / (total + 1)), 0.72])[0]
        )
        y = override.get("y", override.get("position", [0.5, 0.72])[-1])
        return CharacterPlacement(
            cid,
            (float(x), float(y)),
            float(override.get("scale", character.get("scale", 1.0))),
            str(override.get("facing", "camera")),
            bool(override.get("visibility", True)),
            int(override.get("priority", index)),
        )

    def _build_camera(
        self, scene: dict[str, Any], plan: dict[str, Any], duration: float
    ) -> CameraInstruction:
        data = _to_dict(plan.get("camera") or scene.get("camera") or {})
        shot = data.get("shot", data.get("type", "medium"))
        movement = data.get("movement", "static")
        return CameraInstruction(
            shot if shot in CAMERA_SHOTS else "medium",
            movement if movement in CAMERA_MOVEMENTS else "static",
            data.get("focus"),
            float(data.get("zoom", 1.0)),
            float(data.get("pan", 0.0)),
            float(data.get("tilt", 0.0)),
            duration,
        )

    def _build_dialogues(
        self, scene: dict[str, Any], plan: dict[str, Any], duration: float
    ) -> tuple[DialogueInstruction, ...]:
        rows = _dialogue_source(scene, plan)
        if not rows:
            return ()
        cursor, result = 0.0, []
        for order, row in enumerate(rows):
            text = str(row.get("text", ""))
            start = float(row.get("start", cursor))
            length = float(row.get("duration", max(0.8, len(text.split()) / 2.6)))
            end = min(duration, float(row.get("end", start + length)))
            result.append(
                DialogueInstruction(
                    str(row.get("speaker", row.get("character_id", "narrator"))),
                    text,
                    start,
                    end,
                    str(row.get("emotion", "neutral")),
                    order,
                )
            )
            cursor = end + float(row.get("pause_after", 0.35))
        return tuple(result)

    def _build_animation(
        self,
        placements: tuple[CharacterPlacement, ...],
        dialogues: tuple[DialogueInstruction, ...],
        scene: dict[str, Any],
        plan: dict[str, Any],
        duration: float,
    ) -> tuple[AnimationInstruction, ...]:
        rows = plan.get("animation") or scene.get("animation") or []
        result = []
        for row in rows if isinstance(rows, list) else []:
            data = _to_dict(row)
            cid = str(
                data.get(
                    "character_id",
                    data.get(
                        "character",
                        placements[0].character_id if placements else "scene",
                    ),
                )
            )
            action = data.get("action", "talking")
            result.append(
                AnimationInstruction(
                    cid,
                    action if action in ANIMATION_ACTIONS else "talking",
                    float(data.get("start", 0.0)),
                    min(duration, float(data.get("duration", duration))),
                    float(data.get("intensity", 1.0)),
                    bool(data.get("loop", False)),
                )
            )
        spoken = {d.speaker for d in dialogues}
        result.extend(
            AnimationInstruction(
                p.character_id,
                "talking",
                0.0,
                duration,
                1.0,
                bool(p.character_id not in spoken),
            )
            for p in placements
            if p.character_id in spoken
        )
        result.extend(
            AnimationInstruction(p.character_id, "blinking", 0.0, duration, 0.4, True)
            for p in placements
        )
        return tuple(result)

    def _build_audio(
        self,
        dialogues: tuple[DialogueInstruction, ...],
        scene: dict[str, Any],
        plan: dict[str, Any],
    ) -> AudioInstruction:
        data = _to_dict(plan.get("audio") or scene.get("audio") or {})
        return AudioInstruction(
            tuple(d.speaker for d in sorted(dialogues, key=lambda d: d.order)),
            {d.speaker: d.emotion for d in dialogues},
            data.get("background_ambience", scene.get("ambience")),
            data.get("music_layer", scene.get("music")),
            tuple(float(p) for p in data.get("pause_timing", [])),
        )

    def _build_render(
        self, scene: dict[str, Any], plan: dict[str, Any], duration: float
    ) -> RenderInstruction:
        data = _to_dict(plan.get("render") or scene.get("render") or {})
        res = data.get("resolution", self.default_resolution)
        return RenderInstruction(
            (int(res[0]), int(res[1])),
            int(data.get("fps", self.default_fps)),
            duration,
            dict(data.get("workflow_settings", {})),
        )

    def _build_assets(
        self,
        characters: list[dict[str, Any]],
        scene: dict[str, Any],
        plan: dict[str, Any],
    ) -> SceneAssets:
        data = _to_dict(plan.get("assets") or scene.get("assets") or {})
        return SceneAssets(
            data.get("background", scene.get("background")),
            tuple(data.get("props", scene.get("props", ()))),
            {
                str(c.get("id", c.get("name", i))): str(c.get("asset", ""))
                for i, c in enumerate(characters)
                if c.get("asset")
            },
            tuple(data.get("overlays", ())),
        )

    def _prompt_context(
        self, scene: dict[str, Any], plan: dict[str, Any]
    ) -> dict[str, Any]:
        if self.prompt_engine and hasattr(self.prompt_engine, "build_context"):
            return _to_dict(self.prompt_engine.build_context(scene, plan))
        return {
            "scene_summary": scene.get("summary")
            or scene.get("description")
            or scene.get("title", ""),
            "visual_style": plan.get(
                "visual_style", scene.get("visual_style", "production")
            ),
        }


def _to_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, Mapping):
        return dict(value)
    return dict(getattr(value, "__dict__", {}))


def _dialogue_source(
    scene: dict[str, Any], plan: dict[str, Any]
) -> list[dict[str, Any]]:
    rows = (
        plan.get("dialogues")
        or plan.get("dialogue")
        or scene.get("dialogues")
        or scene.get("dialogue")
        or []
    )
    if isinstance(rows, str):
        return [{"speaker": "narrator", "text": rows}]
    return [_to_dict(r) for r in rows]


def _extract_character_refs(scene: dict[str, Any]) -> list[dict[str, Any]]:
    refs = scene.get("characters", [])
    return [{"id": r} if isinstance(r, str) else _to_dict(r) for r in refs]


def _serialise(value: Any) -> Any:
    if is_dataclass(value):
        return {k: _serialise(v) for k, v in asdict(value).items()}
    if isinstance(value, tuple):
        return [_serialise(v) for v in value]
    if isinstance(value, list):
        return [_serialise(v) for v in value]
    if isinstance(value, dict):
        return {k: _serialise(v) for k, v in value.items()}
    return value


def _package_from_dict(data: dict[str, Any]) -> ScenePackage:
    return ScenePackage(
        episode_id=data["episode_id"],
        scene_number=int(data["scene_number"]),
        storyboard_scene=data.get("storyboard_scene", {}),
        director_plan=data.get("director_plan", {}),
        camera=CameraInstruction(**data["camera"]),
        animation=tuple(AnimationInstruction(**x) for x in data.get("animation", [])),
        characters=tuple(
            CharacterPlacement(
                character_id=x["character_id"],
                position=tuple(x.get("position", (0.5, 0.5))),
                scale=x.get("scale", 1.0),
                facing=x.get("facing", "camera"),
                visibility=x.get("visibility", True),
                priority=x.get("priority", 0),
            )
            for x in data.get("characters", [])
        ),
        dialogues=tuple(DialogueInstruction(**x) for x in data.get("dialogues", [])),
        audio=AudioInstruction(
            speaker_order=tuple(data.get("audio", {}).get("speaker_order", ())),
            emotions=data.get("audio", {}).get("emotions", {}),
            background_ambience=data.get("audio", {}).get("background_ambience"),
            music_layer=data.get("audio", {}).get("music_layer"),
            pause_timing=tuple(data.get("audio", {}).get("pause_timing", ())),
        ),
        render=RenderInstruction(
            resolution=tuple(data["render"].get("resolution", (1920, 1080))),
            fps=data["render"].get("fps", 24),
            duration=data["render"].get("duration", 1.0),
            workflow_settings=data["render"].get("workflow_settings", {}),
        ),
        prompt_context=data.get("prompt_context", {}),
        estimated_duration=data.get("estimated_duration", 1.0),
        assets=_assets_from_dict(data.get("assets", {})),
        statistics=SceneStatistics(**data.get("statistics", {})),
    )


def _assets_from_dict(data: dict[str, Any]) -> SceneAssets:
    return SceneAssets(
        background=data.get("background"),
        props=tuple(data.get("props", ())),
        character_assets=dict(data.get("character_assets", {})),
        overlays=tuple(data.get("overlays", ())),
    )
