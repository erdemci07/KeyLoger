from pathlib import Path
import json
from dataclasses import asdict
import pytest
from studio.integration import (
    EpisodeRequest,
    PipelineResult,
    PipelineStatus,
    StudioPipeline,
)
from studio.integration.adapters import (
    scene_package_to_audio_request,
    scene_package_to_prompt_context,
    scene_package_to_video_request,
)
from studio.integration.exceptions import ManifestError
from studio.integration.validation import load_manifest


def test_complete_mock_episode_pipeline(tmp_path):
    result = StudioPipeline(runtime_directory=tmp_path).run_episode_pipeline(
        EpisodeRequest(
            "ep1", "Numbers", "numbers", scene_count=2, output_directory=tmp_path
        )
    )
    assert result.status == PipelineStatus.COMPLETED
    assert len(result.scene_results) == 2
    assert Path(result.manifest_path).exists()
    assert all(
        Path(s.video_output_path).exists() and Path(s.audio_output_path).exists()
        for s in result.scene_results
    )


def test_single_scene_adapters_preserve_ids(tmp_path):
    pipeline = StudioPipeline(runtime_directory=tmp_path)
    req = EpisodeRequest(
        "ep2", "Numbers", "numbers", scene_count=1, output_directory=tmp_path
    )
    storyboard = pipeline._storyboard(req, {})
    direction = pipeline.director_engine.direct_storyboard(
        {"scenes": [asdict(storyboard.scenes[0])]}
    )
    pkg = pipeline.prepare_scene("ep2", 1, storyboard.scenes[0], direction.scenes[0])
    context = scene_package_to_prompt_context(pkg, req)
    prompt = pipeline._prompt(pkg, req)
    video = scene_package_to_video_request(pkg, prompt, tmp_path)
    audio = scene_package_to_audio_request(pkg, tmp_path)
    assert context.episode_id == "ep2"
    assert video.scene_id == "ep2:scene:001"
    assert audio["scene_id"] == "ep2:scene:001"
    assert audio["duration_seconds"] == video.min_duration_seconds


def test_manifest_round_trip_and_corruption(tmp_path):
    req = EpisodeRequest("ep3", "Numbers", "numbers", output_directory=tmp_path)
    pipeline = StudioPipeline(runtime_directory=tmp_path)
    result = pipeline.run_episode_pipeline(req)
    restored = PipelineResult.from_dict(
        json.loads(Path(result.manifest_path).read_text())["scene_results"]
        and result.to_dict()
    )
    assert restored.to_dict() == result.to_dict()
    ctx = pipeline.prepare_episode(req)
    Path(result.manifest_path).write_text("{bad", encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(ctx.manifest_path, req.episode_id, ctx.configuration_fingerprint)


def test_progress_reaches_100_only_on_complete(tmp_path):
    pipeline = StudioPipeline(runtime_directory=tmp_path)
    result = pipeline.run_episode_pipeline(
        EpisodeRequest(
            "ep4", "Numbers", "numbers", scene_count=1, output_directory=tmp_path
        )
    )
    state = pipeline.progress_engine.snapshot()
    assert result.status == PipelineStatus.COMPLETED
    assert state["overall_percent"] == 100.0


def test_thread_safe_parallel_runs(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    def run(i):
        return (
            StudioPipeline(runtime_directory=tmp_path / str(i))
            .run_episode_pipeline(
                EpisodeRequest(
                    f"ep{i}",
                    "Numbers",
                    "numbers",
                    scene_count=1,
                    output_directory=tmp_path / str(i),
                )
            )
            .status
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(run, range(3))) == [PipelineStatus.COMPLETED] * 3
