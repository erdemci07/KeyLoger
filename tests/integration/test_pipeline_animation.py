from studio.integration import StudioPipeline
from studio.integration.contracts import EpisodeRequest, PipelineStatus


def test_pipeline_optional_animation(tmp_path):
    r = StudioPipeline(
        runtime_directory=tmp_path, animation_enabled=True
    ).run_episode_pipeline(
        EpisodeRequest("ep", "T", "topic", scene_count=1, output_directory=tmp_path)
    )
    assert r.status == PipelineStatus.COMPLETED
    assert r.scene_results[0].metadata["animation"]
