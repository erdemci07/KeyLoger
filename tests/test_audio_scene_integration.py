from studio.scene_composer import SceneComposer
from studio.audio import AudioEngine


def test_consumes_scene_package_timing_emotion_and_speakers(tmp_path):
    scene = SceneComposer().compose_scene(
        "story",
        2,
        {
            "duration": 4,
            "dialogues": [
                {
                    "speaker": "minik",
                    "text": "I wonder",
                    "emotion": "thinking",
                    "start": 0,
                    "end": 1,
                },
                {
                    "speaker": "fistik",
                    "text": "Surprise!",
                    "emotion": "surprised",
                    "start": 2,
                    "end": 3,
                },
            ],
        },
    )
    pkg = AudioEngine(
        output_directory=tmp_path / "o", cache_directory=tmp_path / "c"
    ).generate_scene_audio(scene)
    assert len(pkg.clips) == 2
    assert {c.speaker for c in pkg.clips} == {"minik", "fistik"}
