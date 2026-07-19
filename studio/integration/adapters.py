"""Explicit deterministic adapters between completed engines."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Mapping
from studio.prompt_engine import PromptContext
from studio.queue_manager import RenderJob as QueueRenderJob
from studio.video_engine import RenderJob as VideoRenderJob
from studio.audio.models import SceneAudioPackage
from .contracts import ScenePipelineResult, PipelineStatus, PipelineWarning
from .validation import require_positive_seconds, require_text, scene_id


def to_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return dict(value)
    if is_dataclass(value):
        return asdict(value)
    return dict(getattr(value, "__dict__", {}))


def planner_to_storyboard_input(plan: Any, request: Any) -> dict[str, Any]:
    data = to_dict(plan)
    return {
        "episode_id": request.episode_id,
        "title": data.get("title", request.title),
        "topic": data.get("topic", request.topic),
        "target_age": data.get("target_age", request.target_age),
        "language": data.get("language", request.language),
        "scenes": data.get("scenes", []),
    }


def storyboard_to_director_input(storyboard: Any) -> dict[str, Any]:
    return to_dict(storyboard)


def director_to_scene_composer_input(
    storyboard_scene: Any, director_scene: Any
) -> dict[str, Any]:
    scene = to_dict(storyboard_scene)
    direction = to_dict(director_scene)
    timing = to_dict(direction.get("timing"))
    camera = to_dict(direction.get("camera"))
    return {
        "duration_seconds": timing.get("duration_seconds")
        or scene.get("duration_seconds")
        or scene.get("duration"),
        "camera": {
            "shot": camera.get("framing", "medium"),
            "movement": camera.get("movement", "static"),
            "focus": camera.get("focus_subject"),
        },
        "speaking_order": direction.get("speaking_order", []),
        "animation": to_dict(direction.get("animation")),
        "emotion": to_dict(direction.get("emotion")),
        "metadata": {"director_scene_id": direction.get("scene_id")},
    }


def scene_package_to_prompt_context(
    package: Any, request: Any | None = None
) -> PromptContext:
    scene = to_dict(getattr(package, "storyboard_scene", {}))
    goal = to_dict(scene.get("learning_goal")).get(
        "category", scene.get("learning_goal", getattr(request, "topic", "education"))
    )
    return PromptContext(
        episode_id=require_text(getattr(package, "episode_id", None), "episode_id"),
        scene_number=int(getattr(package, "scene_number")),
        topic=getattr(request, "topic", scene.get("topic", "education")),
        scene_title=scene.get("title", f"Scene {getattr(package, 'scene_number')}"),
        scene_description=scene.get(
            "summary", scene.get("description", "educational scene")
        ),
        educational_goal=str(goal),
        age_group=getattr(request, "target_age", "4-6"),
        emotion=to_dict(scene.get("emotion")).get("primary", "happy"),
        camera={
            "shot": getattr(getattr(package, "camera"), "shot", "medium"),
            "movement": getattr(getattr(package, "camera"), "movement", "static"),
        },
        environment={
            "name": scene.get("environment", scene.get("location", "classroom")),
            "description": scene.get("environment", ""),
        },
        characters=list(getattr(package, "characters", ())),
        style="educational",
        duration=float(getattr(package, "estimated_duration", 1.0)),
        fps=int(getattr(getattr(package, "render"), "fps", 24)),
        language=getattr(request, "language", "en"),
        animation={
            "actions": [
                getattr(a, "action", "talking")
                for a in getattr(package, "animation", ())
            ]
            or ["talking"]
        },
        lighting="soft light",
    )


def scene_package_to_video_request(
    package: Any, prompt_package: Any, output_dir: str | Path
) -> VideoRenderJob:
    episode_id = require_text(getattr(package, "episode_id", None), "episode_id")
    number = int(getattr(package, "scene_number"))
    render = getattr(package, "render")
    output = Path(output_dir) / episode_id / "video" / f"scene_{number:03d}.mp4"
    image = Path(output_dir) / episode_id / "references" / f"scene_{number:03d}.png"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b"mock-reference")
    return VideoRenderJob(
        image_path=image,
        prompt=getattr(prompt_package, "full_positive_prompt", str(prompt_package)),
        negative_prompt=getattr(prompt_package, "full_negative_prompt", ""),
        output_dir=output.parent,
        scene_id=scene_id(episode_id, number),
        min_duration_seconds=require_positive_seconds(
            getattr(render, "duration", getattr(package, "estimated_duration", 1.0))
        ),
        max_retries=int(getattr(render, "workflow_settings", {}).get("max_retries", 0)),
        metadata={
            "episode_id": episode_id,
            "scene_number": number,
            "duration_seconds": float(getattr(render, "duration")),
            "output_path": str(output),
            "resolution": tuple(getattr(render, "resolution", (1920, 1080))),
            "fps": getattr(render, "fps", 24),
            "workflow_settings": dict(getattr(render, "workflow_settings", {})),
        },
    )


def scene_package_to_audio_request(
    package: Any, output_dir: str | Path
) -> dict[str, Any]:
    episode_id = require_text(getattr(package, "episode_id", None), "episode_id")
    number = int(getattr(package, "scene_number"))
    return {
        "episode_id": episode_id,
        "scene_id": scene_id(episode_id, number),
        "scene_number": number,
        "duration_seconds": require_positive_seconds(
            getattr(package, "estimated_duration", 1.0)
        ),
        "dialogue": [to_dict(d) for d in getattr(package, "dialogues", ())],
        "speaker_assignments": list(
            getattr(getattr(package, "audio", None), "speaker_order", ())
        ),
        "voice_assignments": {},
        "output_path": str(
            Path(output_dir) / episode_id / "audio" / f"scene_{number:03d}.wav"
        ),
        "music": getattr(getattr(package, "audio", None), "music_layer", None),
        "ambience": getattr(
            getattr(package, "audio", None), "background_ambience", None
        ),
    }


def queue_job_to_video_request(job: QueueRenderJob) -> VideoRenderJob:
    return VideoRenderJob(
        image_path=job.input_image or job.workflow_path or ".",
        prompt=job.prompt,
        negative_prompt=job.negative_prompt,
        output_dir=Path(job.output_path or "outputs/videos").parent,
        scene_id=f"{job.episode_id}:scene:{job.scene_number:03d}",
        max_retries=job.retry_count,
        metadata={
            "job_id": job.job_id,
            "episode_id": job.episode_id,
            "scene_number": job.scene_number,
        },
    )


def video_result_to_scene_result(
    package: Any, video_path: str | Path
) -> ScenePipelineResult:
    episode_id = getattr(package, "episode_id")
    number = int(getattr(package, "scene_number"))
    return ScenePipelineResult(
        episode_id,
        scene_id(episode_id, number),
        number,
        PipelineStatus.RENDERING_VIDEO,
        float(getattr(package, "estimated_duration", 0.0)),
        video_output_path=str(video_path),
    )


def audio_result_to_scene_result(
    package: Any, audio_result: SceneAudioPackage
) -> ScenePipelineResult:
    episode_id = getattr(package, "episode_id")
    number = int(getattr(package, "scene_number"))
    warnings = [
        PipelineWarning(
            "audio_warning", w, "generating_audio", scene_id(episode_id, number)
        )
        for w in audio_result.warnings
    ]
    return ScenePipelineResult(
        episode_id,
        scene_id(episode_id, number),
        number,
        PipelineStatus.GENERATING_AUDIO,
        audio_result.duration,
        audio_output_path=audio_result.scene_wav_path,
        warnings=warnings,
    )
