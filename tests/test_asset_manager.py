from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from minikfistik_studio import AssetManager


def test_create_episode_builds_expected_tree_and_metadata(tmp_path):
    manager = AssetManager(
        tmp_path / "exports",
        resolution="1280x720",
        fps=30,
        scene_count=12,
        duration=96.5,
        workflow_version="2.0.0",
        generator_version="3.1.4",
    )

    episode_dir = manager.create_episode()

    assert episode_dir.name == "Episode_0001"
    assert manager.get_storyboard_path() == episode_dir / "storyboard.json"
    assert manager.get_storyboard_path().is_file()
    assert manager.get_script_path() == episode_dir / "script.json"
    assert manager.get_script_path().is_file()
    assert manager.get_scene_path(1, ".MP4") == episode_dir / "scenes" / "scene01.mp4"
    assert manager.get_final_video_path() == episode_dir / "merged" / "episode.mp4"
    assert manager.get_thumbnail_path() == episode_dir / "thumbs" / "thumbnail.png"
    assert (episode_dir / "logs").is_dir()

    metadata = json.loads(manager.get_metadata_path().read_text(encoding="utf-8"))
    assert metadata["episode_id"] == "Episode_0001"
    assert metadata["resolution"] == "1280x720"
    assert metadata["fps"] == 30
    assert metadata["scene_count"] == 12
    assert metadata["duration"] == 96.5
    assert metadata["workflow_version"] == "2.0.0"
    assert metadata["generator_version"] == "3.1.4"
    assert metadata["status"] == "created"
    assert "created_at" in metadata


def test_never_overwrites_existing_episode(tmp_path):
    exports = tmp_path / "exports"
    (exports / "Episode_0001").mkdir(parents=True)
    (exports / "Episode_0003").mkdir()

    manager = AssetManager(exports)

    assert manager.create_episode().name == "Episode_0004"


def test_resume_support_returns_next_missing_scene(tmp_path):
    manager = AssetManager(tmp_path / "exports")
    manager.create_episode()
    manager.get_scene_path(1, "mp4").write_text("done", encoding="utf-8")
    manager.get_scene_path(2, "mp4").write_text("done", encoding="utf-8")
    manager.get_scene_path(3, "mp4").write_text("done", encoding="utf-8")
    manager.get_scene_path(7, "wav").write_text("audio", encoding="utf-8")

    assert manager.get_next_scene_number("mp4") == 4


def test_thread_safe_episode_creation(tmp_path):
    exports = tmp_path / "exports"

    def create_one() -> str:
        return AssetManager(exports).create_episode().name

    with ThreadPoolExecutor(max_workers=8) as executor:
        names = list(executor.map(lambda _: create_one(), range(20)))

    assert sorted(names) == [f"Episode_{number:04d}" for number in range(1, 21)]


def test_cleanup_temp_removes_only_temp_assets(tmp_path):
    manager = AssetManager(tmp_path / "exports")
    manager.create_episode()
    temp_dir = manager.episode_dir / "temp"
    temp_dir.mkdir(exist_ok=True)
    (temp_dir / "scratch.bin").write_text("temp", encoding="utf-8")
    tmp_file = manager.episode_dir / "scenes" / "scene01.tmp"
    tmp_file.write_text("temp", encoding="utf-8")
    keep_file = manager.get_scene_path(1, "mp4")
    keep_file.write_text("keep", encoding="utf-8")

    manager.cleanup_temp()

    assert not temp_dir.exists()
    assert not tmp_file.exists()
    assert keep_file.exists()


@pytest.mark.parametrize("extension", ["", ".bad-name", "mp4/evil"])
def test_rejects_unsafe_extensions(tmp_path, extension):
    manager = AssetManager(tmp_path / "exports")
    manager.create_episode()

    with pytest.raises(ValueError):
        manager.get_scene_path(1, extension)
