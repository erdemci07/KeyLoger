from studio.integration.pipeline import StudioPipeline
from studio.integration.contracts import EpisodeRequest


def test_pipeline_can_export_after_animation_stage(tmp_path):
    pipeline = StudioPipeline(
        runtime_directory=tmp_path / "runtime",
        dry_run=True,
        mock_mode=True,
        animation_enabled=True,
        export_enabled=True,
    )
    result = pipeline.run_episode_pipeline(
        EpisodeRequest(
            "pipe_export",
            "Pipe Export",
            "numbers",
            scene_count=1,
            output_directory=tmp_path / "runtime",
            dry_run=True,
            mock_mode=True,
        )
    )
    assert result.export_manifest_path is not None
    assert (tmp_path / "runtime" / "output" / "pipe_export" / "manifest.json").exists()
