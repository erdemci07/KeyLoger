from pathlib import Path
from studio.animation import AnimationEngine
from studio.scene_composer import SceneComposer
from studio.audio.timeline import AudioTimeline, AudioTrack, TimelineEvent


def pkg():
    return SceneComposer().compose_scene(
        "ep",
        1,
        {
            "duration": 3,
            "characters": ["a", "b"],
            "dialogue": [
                {"speaker": "a", "text": "hi", "start": 0, "end": 1},
                {"speaker": "b", "text": "yo", "start": 1.2, "end": 2},
            ],
        },
        {"duration": 3},
        [{"id": "a"}, {"id": "b"}],
    )


def test_animate_scene_mock(tmp_path):
    video = tmp_path / "v.mp4"
    audio = tmp_path / "a.wav"
    video.write_bytes(b"v")
    audio.write_bytes(b"a")
    tl = AudioTimeline(
        "tl",
        "ep",
        1,
        0,
        3,
        tracks=(
            AudioTrack(
                "dialogue",
                "dialogue",
                0,
                3,
                (TimelineEvent("d", "dialogue", "dialogue", 0, 1, str(audio), "a"),),
            ),
        ),
    )
    out = AnimationEngine(output_directory=tmp_path / "anim").animate_scene(
        pkg(), video, tl
    )
    assert Path(out.animated_video_path).exists()
    assert Path(out.timeline_path).exists()


def test_provider_registry(tmp_path):
    e = AnimationEngine(output_directory=tmp_path)
    assert "mock" in e.list_providers()
    assert e.health_check()["mock"]["ok"]
