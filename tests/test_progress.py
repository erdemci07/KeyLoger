import json
import threading

from studio.progress import ProgressEngine, format_duration, format_eta


def test_starting_episode(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(3)
    snap = engine.snapshot()
    assert snap["stage"] == "episode"
    assert snap["total_scenes"] == 3
    assert snap["is_running"] is True
    assert snap["is_completed"] is False


def test_scene_and_overall_progress_calculation(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(18)
    for scene in range(1, 5):
        engine.start_scene(scene, f"Scene {scene}")
        engine.complete_scene(scene, duration_seconds=1)
    engine.start_scene(5, "Scene 5 is rendering")
    engine.update_scene_progress(50)
    snap = engine.snapshot()
    assert snap["scene_percent"] == 50.0
    assert snap["overall_percent"] == 25.0


def test_completed_scene_tracking_and_eta(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(4)
    engine.start_scene(1, "one")
    engine.complete_scene(1, duration_seconds=10)
    snap = engine.snapshot()
    assert snap["completed_scenes"] == 1
    assert snap["failed_scenes"] == 0
    assert snap["estimated_remaining_seconds"] == 30
    assert snap["eta_text"] == "30s"


def test_failed_scene_tracking(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(2)
    engine.start_scene(1, "one")
    engine.fail_scene(1, "boom")
    snap = engine.snapshot()
    assert snap["failed_scenes"] == 1
    assert snap["has_error"] is True
    assert snap["error_message"] == "boom"


def test_reset(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(2)
    engine.reset()
    snap = engine.snapshot()
    assert snap["is_running"] is False
    assert snap["total_scenes"] == 0
    assert snap["overall_percent"] == 0.0


def test_snapshot_json_serialization(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(1)
    json.dumps(engine.snapshot())


def test_percentage_clamping(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(1)
    engine.start_scene(1, "one")
    engine.update_scene_progress(150)
    assert engine.snapshot()["scene_percent"] == 100.0
    engine.update_scene_progress(-20)
    assert engine.snapshot()["scene_percent"] == 0.0


def test_atomic_persistence(tmp_path):
    path = tmp_path / "runtime" / "progress.json"
    engine = ProgressEngine(path)
    engine.start_episode(2)
    assert path.exists()
    data = json.loads(path.read_text())
    assert data["total_scenes"] == 2
    assert not list(path.parent.glob("*.tmp"))


def test_loading_corrupted_state_safely(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text("{not valid json", encoding="utf-8")
    engine = ProgressEngine(path)
    snap = engine.load_existing_state()
    assert snap["is_running"] is False
    assert snap["has_error"] is False


def test_loading_existing_state_never_marks_running(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text(
        json.dumps({"total_scenes": 1, "is_running": True, "is_completed": True}),
        encoding="utf-8",
    )
    engine = ProgressEngine(path)
    snap = engine.load_existing_state()
    assert snap["is_running"] is False
    assert snap["is_completed"] is True


def test_thread_safe_concurrent_updates(tmp_path):
    engine = ProgressEngine(tmp_path / "progress.json")
    engine.start_episode(10)

    def worker(scene):
        engine.start_scene(scene, f"scene {scene}")
        engine.update_scene_progress(50)
        engine.complete_scene(scene, duration_seconds=1)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(1, 11)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    snap = engine.snapshot()
    assert snap["completed_scenes"] == 10
    assert snap["overall_percent"] == 100.0
    assert (
        json.loads((tmp_path / "progress.json").read_text())["completed_scenes"] == 10
    )


def test_format_helpers():
    assert format_duration(65) == "1m 5s"
    assert format_duration(3661) == "1h 1m 1s"
    assert format_eta(None) == "Calculating..."
