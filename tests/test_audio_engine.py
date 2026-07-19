from studio.audio import AudioEngine, AudioRequest


def test_engine_registration_switching_and_cache(tmp_path):
    e = AudioEngine(
        output_directory=tmp_path / "out", cache_directory=tmp_path / "cache"
    )
    assert e.list_providers() == ("mock",)
    e.select_provider("mock")
    r1 = e.generate_dialogue(AudioRequest("hello", speaker="a"))
    r2 = e.generate_dialogue(AudioRequest("hello", speaker="a"))
    assert r1.clip and r2.cached


def test_scene_and_episode_audio_output(tmp_path):
    from studio.scene_composer import SceneComposer

    scene = SceneComposer().compose_scene(
        "ep",
        1,
        {
            "dialogues": [
                {"speaker": "a", "text": "hello", "emotion": "curious"},
                {"speaker": "b", "text": "hi", "start": 1.0},
            ],
            "duration": 3,
            "audio": {"background_ambience": "missing"},
        },
    )
    e = AudioEngine(
        output_directory=tmp_path / "out", cache_directory=tmp_path / "cache"
    )
    pkg = e.generate_scene_audio(scene)
    assert (tmp_path / "out" / "ep" / "scenes" / "scene_001" / "scene.wav").exists()
    assert "ambience asset unavailable" in " ".join(pkg.warnings)
    resumed = e.generate_scene_audio(scene)
    assert resumed.warnings
    ep = e.generate_episode_audio([scene])
    assert ep.scenes and (tmp_path / "out" / "ep" / "episode.wav").exists()
