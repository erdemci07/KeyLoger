from __future__ import annotations
from pathlib import Path
from typing import Any
from studio.audio.timeline import AudioTimeline
from .models import AnimationRequest, AnimationSettings


def scene_id(episode_id: str, number: int) -> str:
    return f"{episode_id}:scene:{number:03d}"


def audio_timeline_to_lipsync_tracks(
    audio_timeline: AudioTimeline, speaker_to_character: dict[str, str]
) -> list[dict[str, Any]]:
    tracks = []
    for e in audio_timeline.ordered_events():
        if e.kind == "dialogue" or e.speaker:
            sp = e.speaker or e.metadata.get("speaker") or e.track_id
            if sp in speaker_to_character:
                tracks.append(
                    {
                        "speaker_id": sp,
                        "character_id": speaker_to_character[sp],
                        "start_time_seconds": float(e.start),
                        "end_time_seconds": float(e.end),
                        "event_id": e.event_id,
                    }
                )
    return tracks


def scene_result_to_animation_request(
    scene_result: Any,
    scene_package: Any,
    audio_timeline: AudioTimeline | None = None,
    output_dir: str | Path = "runtime/animation",
    settings: AnimationSettings | None = None,
) -> AnimationRequest:
    eid = getattr(
        scene_package, "episode_id", getattr(scene_result, "episode_id", "episode")
    )
    num = int(
        getattr(scene_package, "scene_number", getattr(scene_result, "scene_number", 1))
    )
    sid = getattr(scene_result, "scene_id", scene_id(eid, num))
    chars = tuple(c.character_id for c in getattr(scene_package, "characters", ()))
    speakers = tuple(
        getattr(getattr(scene_package, "audio", None), "speaker_order", ())
        or [getattr(d, "speaker", "") for d in getattr(scene_package, "dialogues", ())]
    )
    mapping = {
        s: (s if s in chars else chars[min(i, len(chars) - 1)] if chars else s)
        for i, s in enumerate(speakers)
        if s
    }
    return AnimationRequest(
        eid,
        sid,
        num,
        str(getattr(scene_result, "video_output_path", None)),
        (
            str(getattr(scene_result, "audio_output_path", None))
            if getattr(scene_result, "audio_output_path", None)
            else None
        ),
        str(
            Path(output_dir)
            / eid
            / "scenes"
            / f"scene_{num:03d}"
            / "animated_scene.mp4"
        ),
        float(
            getattr(
                scene_package,
                "estimated_duration",
                getattr(scene_result, "duration_seconds", 1),
            )
        ),
        chars,
        mapping,
        None,
        settings or AnimationSettings(),
        {"audio_timeline": audio_timeline.to_dict() if audio_timeline else None},
    )


def animation_result_to_scene_pipeline_result(scene_result: Any, package: Any):
    scene_result.video_output_path = package.animated_video_path
    scene_result.metadata = {
        **getattr(scene_result, "metadata", {}),
        "animation": package.to_dict(),
    }
    return scene_result


def scene_package_to_animation_timeline(
    package: Any, engine: Any, audio_timeline: AudioTimeline | None = None
):
    return engine.create_animation_timeline(package, audio_timeline)
