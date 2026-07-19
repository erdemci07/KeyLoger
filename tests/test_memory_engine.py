from concurrent.futures import ThreadPoolExecutor
import json

from studio.memory_engine import MemoryEngine


def episode(episode_id="ep1", topic="colors and shapes", dialogue="Hello red triangle"):
    return {
        "episode_id": episode_id,
        "topic": topic,
        "date": f"2026-01-0{episode_id[-1]}T00:00:00+00:00",
        "characters": [{"name": "Fistik", "dialogue_count": 1, "screen_time": 12}],
        "learning": {"goals": ["recognize colors"], "level": "Beginner"},
        "storyboard_summary": "A gentle lesson.",
        "vocabulary": {"words": ["red", "triangle"]},
        "environments": [{"name": "classroom"}],
        "cameras": [{"shot_type": "close-up"}],
        "animations_used": ["wave"],
        "duration": 60,
        "scenes": [
            {
                "scene_id": "s1",
                "dialogues": [{"text": dialogue, "character": "Fistik"}],
                "environment": "classroom",
                "camera": "close-up",
                "duration": 20,
            }
        ],
    }


def test_save_load_and_exists(tmp_path):
    engine = MemoryEngine(tmp_path / "memory", tmp_path / "backup")
    saved = engine.save_episode(episode())
    assert saved.episode_id == "ep1"
    assert engine.episode_exists("ep1")
    assert engine.load_episode("ep1").topic == "colors and shapes"


def test_cache_invalidates_when_file_changes(tmp_path):
    engine = MemoryEngine(tmp_path / "memory", tmp_path / "backup")
    engine.save_episode(episode())
    assert engine.load_episode("ep1").topic == "colors and shapes"
    path = tmp_path / "memory" / "episodes" / "ep1.json"
    data = json.loads(path.read_text())
    data["topic"] = "animals"
    path.write_text(json.dumps(data))
    assert engine.load_episode("ep1").topic == "animals"


def test_statistics_and_repetition(tmp_path):
    engine = MemoryEngine(tmp_path / "memory", tmp_path / "backup")
    engine.save_episode(episode("ep1"))
    engine.save_episode(
        episode("ep2", topic="primary colors", dialogue="Hello red triangle")
    )
    stats = engine.statistics()
    assert stats["episode_count"] == 2
    assert stats["most_used_environment"] == "classroom"
    assert stats["dialogue_repetition_percent"] == 100.0
    assert "classroom" in engine.find_repeated_environments()
    assert "close-up" in engine.find_repeated_camera()
    assert "hello red triangle" in engine.find_repeated_dialogues()


def test_backup_and_restore(tmp_path):
    engine = MemoryEngine(tmp_path / "memory", tmp_path / "backup")
    engine.save_episode(episode())
    backup = engine.backup()
    (tmp_path / "memory" / "episodes" / "ep1.json").unlink()
    assert not engine.episode_exists("ep1")
    engine.restore(backup)
    assert engine.episode_exists("ep1")


def test_thread_safety(tmp_path):
    engine = MemoryEngine(tmp_path / "memory", tmp_path / "backup")
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(
            pool.map(
                lambda i: engine.save_episode(episode(f"ep{i}", topic=f"topic {i}")),
                range(1, 5),
            )
        )
    assert engine.statistics()["episode_count"] == 4


def test_similarity_and_progression_and_vocabulary(tmp_path):
    engine = MemoryEngine(tmp_path / "memory", tmp_path / "backup")
    engine.save_episode(episode("ep1", topic="red colors and shapes"))
    engine.save_episode(episode("ep2", topic="forest animals"))
    matches = engine.find_similar_topics("blue colors")
    assert matches[0]["topic"] == "red colors and shapes"
    assert engine.find_learning_progress()["levels"]["Beginner"] == 2
    assert engine.find_known_vocabulary() == ["red", "triangle"]
