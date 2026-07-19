from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.storyboard_engine import (
    SceneCamera, SceneDialogue, SceneEmotion, SceneLearningGoal, SceneTiming,
    StoryboardEngine,
)


class Characters:
    characters = {"Mina": object(), "Fistik": object()}


def make_scene(engine, number=1, title="Intro", seconds=5):
    return engine.create_scene(
        scene_number=number,
        title=title,
        summary="A short educational scene.",
        purpose="Teach one idea.",
        characters=["Mina"],
        location="classroom",
        environment="bright",
        time_of_day="morning",
        weather="sunny",
        learning_goal=SceneLearningGoal("colors", "Recognize red"),
        emotion=SceneEmotion("curious"),
        camera=SceneCamera("wide", "pan", "Mina", "medium"),
        dialogues=[SceneDialogue("Mina", "Red is a bright color!", "happy", 0.2, 1)],
        timing=SceneTiming(seconds, seconds - 1, seconds + 1),
    )


def test_creation_under_performance_budget_for_20_scenes():
    engine = StoryboardEngine(character_engine=Characters())
    scenes = [make_scene(engine, i, f"Scene {i}") for i in range(1, 21)]
    start = time.perf_counter()
    storyboard = engine.create_storyboard("ep1", "Colors", "primary colors", "4-6", scenes=scenes)
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert storyboard.scene_count == 20
    assert storyboard.version == "1.0"
    assert elapsed_ms < 20


def test_validation_accepts_valid_storyboard_and_rejects_invalid_character():
    engine = StoryboardEngine(character_engine=Characters())
    storyboard = engine.create_storyboard("ep1", "Colors", "red", "4-6", scenes=[make_scene(engine)])
    assert engine.validate_storyboard(storyboard) == []
    storyboard.scenes[0].characters = ["Unknown"]
    assert "character does not exist" in engine.validate_storyboard(storyboard)[0]


def test_validation_rejects_empty_dialogue_missing_title_and_bad_timing():
    engine = StoryboardEngine()
    scene = make_scene(engine)
    scene.dialogues[0].text = " "
    scene.title = ""
    scene.timing = SceneTiming(10, 20, 30)
    storyboard = engine.create_storyboard("ep1", "Colors", "red", "4-6", scenes=[scene])
    errors = engine.validate_storyboard(storyboard)
    assert any("title is required" in e for e in errors)
    assert any("empty dialogue" in e for e in errors)
    assert any("timing" in e for e in errors)


def test_export_and_import_round_trip(tmp_path):
    engine = StoryboardEngine(character_engine=Characters())
    storyboard = engine.create_storyboard("ep1", "Colors", "red", "4-6", scenes=[make_scene(engine)])
    path = engine.export_json(storyboard, tmp_path / "storyboard.json")
    imported = engine.import_json(path)
    assert imported.episode_id == storyboard.episode_id
    assert imported.scenes[0].dialogues[0].text == "Red is a bright color!"
    assert imported.scene_count == 1


def test_scene_ordering_and_insertion_renumbers_scenes():
    engine = StoryboardEngine()
    storyboard = engine.create_storyboard("ep1", "Colors", "red", "4-6")
    engine.add_scene(storyboard, make_scene(engine, title="A"))
    engine.add_scene(storyboard, make_scene(engine, title="B"))
    engine.insert_scene(storyboard, 1, make_scene(engine, title="Inserted"))
    assert [s.scene_number for s in storyboard.scenes] == [1, 2, 3]
    assert [s.title for s in storyboard.scenes] == ["A", "Inserted", "B"]
    engine.reorder_scene(storyboard, 2, 0)
    assert [s.title for s in storyboard.scenes] == ["B", "A", "Inserted"]
    removed = engine.remove_scene(storyboard, 2)
    assert removed.title == "A"
    assert [s.scene_number for s in storyboard.scenes] == [1, 2]


def test_duration_estimation():
    engine = StoryboardEngine()
    storyboard = engine.create_storyboard(
        "ep1", "Colors", "red", "4-6", scenes=[make_scene(engine, seconds=5), make_scene(engine, seconds=7)]
    )
    assert engine.estimate_duration(storyboard) == 12
    assert storyboard.estimated_duration == 12


def test_thread_safety_for_concurrent_adds():
    engine = StoryboardEngine()
    storyboard = engine.create_storyboard("ep1", "Colors", "red", "4-6")

    def add(index):
        engine.add_scene(storyboard, make_scene(engine, title=f"S{index}"))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(add, range(30)))

    assert storyboard.scene_count == 30
    assert sorted(s.scene_number for s in storyboard.scenes) == list(range(1, 31))
    assert engine.validate_storyboard(storyboard) == []
