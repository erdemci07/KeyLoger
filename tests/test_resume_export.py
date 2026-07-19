from studio.export import MergeEngine
from studio.integration.contracts import PipelineStatus, ScenePipelineResult


def test_resume_export_reuses_completed_manifest(tmp_path):
    v = tmp_path / "v.mp4"
    a = tmp_path / "a.wav"
    v.write_bytes(b"v")
    a.write_bytes(b"a")
    s = ScenePipelineResult(
        "e",
        "s1",
        1,
        PipelineStatus.COMPLETED,
        1.0,
        video_output_path=str(v),
        audio_output_path=str(a),
    )
    engine = MergeEngine(output_root=tmp_path / "out")
    first = engine.export_episode("e", "Title", scenes=[s])
    second = engine.resume_export("e", "Title", scenes=[s])
    assert first["fingerprint"] == second["fingerprint"]
