from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.animation import AnimationEngine, MockAnimationProvider
from studio.scene_composer import SceneComposer
from studio.audio.timeline import AudioTimeline, AudioTrack, TimelineEvent


def main():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        video = root / "scene.mp4"
        audio = root / "scene.wav"
        video.write_bytes(b"video")
        audio.write_bytes(b"audio")
        package = SceneComposer().compose_scene(
            "smoke_ep",
            1,
            {
                "duration": 4,
                "characters": ["c1", "c2"],
                "dialogue": [
                    {
                        "speaker": "c1",
                        "text": "Hi",
                        "start": 0.2,
                        "end": 1.0,
                        "emotion": "happy",
                    },
                    {
                        "speaker": "c2",
                        "text": "Hello",
                        "start": 1.4,
                        "end": 2.4,
                        "emotion": "thinking",
                    },
                ],
            },
            {"duration": 4},
            [{"id": "c1"}, {"id": "c2"}],
        )
        tl = AudioTimeline(
            "tl",
            "smoke_ep",
            1,
            0,
            4,
            tracks=(
                AudioTrack(
                    "dialogue",
                    "dialogue",
                    0,
                    4,
                    (
                        TimelineEvent(
                            "d1", "dialogue", "dialogue", 0.2, 1.0, str(audio), "c1"
                        ),
                        TimelineEvent(
                            "d2", "dialogue", "dialogue", 1.4, 2.4, str(audio), "c2"
                        ),
                    ),
                ),
            ),
        )
        engine = AnimationEngine(
            output_directory=root / "animation", providers=[MockAnimationProvider()]
        )
        timeline = engine.create_animation_timeline(package, tl)
        pkg = engine.animate_scene(package, video, tl)
        assert (
            Path(pkg.animated_video_path).exists()
            and Path(pkg.timeline_path).exists()
            and Path(pkg.manifest_path).exists()
        )
        print(
            f"animation smoke ok: events={len(timeline.events())} provider={pkg.provider} output={pkg.animated_video_path}"
        )


if __name__ == "__main__":
    main()
