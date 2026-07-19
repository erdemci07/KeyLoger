from concurrent.futures import ThreadPoolExecutor

import pytest

from studio.scene_composer import SceneComposer, ScenePackage


def sample_scene():
    return {
        "title": "Market arrival",
        "characters": ["Ada", "Mert"],
        "dialogues": [
            {"speaker": "Ada", "text": "We made it to the market", "emotion": "happy"},
            {
                "speaker": "Mert",
                "text": "Let's find the glowing pistachio",
                "emotion": "curious",
            },
        ],
        "background": "market_square.png",
        "ambience": "busy_market",
    }


def sample_plan():
    return {
        "camera": {"shot": "wide", "movement": "tracking", "focus": "Ada", "zoom": 1.1},
        "placements": {
            "Ada": {"position": [0.35, 0.7], "scale": 1.0},
            "Mert": {"position": [0.65, 0.7], "facing": "left"},
        },
        "render": {"resolution": [1280, 720], "fps": 30},
        "audio": {"music_layer": "adventure_light", "pause_timing": [1.2]},
    }


def test_scene_composition():
    package = SceneComposer().compose_scene("ep-1", 1, sample_scene(), sample_plan())
    assert isinstance(package, ScenePackage)
    assert package.episode_id == "ep-1"
    assert package.scene_number == 1
    assert package.render.resolution == (1280, 720)
    assert package.assets.background == "market_square.png"


def test_validation_rejects_bad_render_settings():
    package = SceneComposer().compose_scene("ep-1", 1, sample_scene(), sample_plan())
    bad = package.__class__(
        **{
            **package.__dict__,
            "render": package.render.__class__(
                (0, 720), 30, package.render.duration, {}
            ),
        }
    )
    with pytest.raises(ValueError, match="Render settings"):
        SceneComposer().validate_scene(bad)


def test_duration_estimation_from_dialogue():
    duration = SceneComposer().estimate_duration(sample_scene(), {})
    assert duration >= 3.0


def test_character_placement():
    package = SceneComposer().compose_scene("ep-1", 1, sample_scene(), sample_plan())
    ada = next(c for c in package.characters if c.character_id == "Ada")
    assert ada.position == (0.35, 0.7)
    assert ada.visibility is True


def test_camera_generation():
    package = SceneComposer().compose_scene("ep-1", 1, sample_scene(), sample_plan())
    assert package.camera.shot == "wide"
    assert package.camera.movement == "tracking"
    assert package.camera.focus == "Ada"


def test_audio_preparation():
    package = SceneComposer().compose_scene("ep-1", 1, sample_scene(), sample_plan())
    assert package.audio.speaker_order == ("Ada", "Mert")
    assert package.audio.emotions["Ada"] == "happy"
    assert package.audio.background_ambience == "busy_market"
    assert package.audio.music_layer == "adventure_light"


def test_json_round_trip():
    composer = SceneComposer()
    package = composer.compose_scene("ep-1", 1, sample_scene(), sample_plan())
    restored = composer.import_json(composer.export_json(package))
    assert restored == package


def test_thread_safety():
    composer = SceneComposer()
    with ThreadPoolExecutor(max_workers=8) as pool:
        packages = list(
            pool.map(
                lambda i: composer.compose_scene(
                    "ep-1", i, sample_scene(), sample_plan()
                ),
                range(1, 17),
            )
        )
    assert [p.scene_number for p in packages] == list(range(1, 17))
    assert all(p.camera.shot == "wide" for p in packages)
