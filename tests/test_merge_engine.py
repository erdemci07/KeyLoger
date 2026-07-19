from studio.export import MergeEngine
from studio.integration.contracts import PipelineStatus, ScenePipelineResult


def scene(tmp_path, n):
    v = tmp_path / f"s{n}.mp4"
    a = tmp_path / f"s{n}.wav"
    v.write_bytes(b"v")
    a.write_bytes(b"a")
    return ScenePipelineResult(
        "e",
        f"s{n}",
        n,
        PipelineStatus.COMPLETED,
        2.0,
        video_output_path=str(v),
        audio_output_path=str(a),
    )


def test_merge_engine_exports_all_deliverables_without_ffmpeg(monkeypatch, tmp_path):
    monkeypatch.setattr("shutil.which", lambda name: None)
    m = MergeEngine(output_root=tmp_path / "out", cache=None).export_episode(
        "e", "Title", scenes=[scene(tmp_path, 1), scene(tmp_path, 2)]
    )
    out = tmp_path / "out" / "e"
    for name in [
        "episode.mp4",
        "episode.wav",
        "episode.srt",
        "episode.vtt",
        "thumbnail.png",
        "metadata.json",
        "chapters.json",
        "manifest.json",
    ]:
        assert (out / name).exists()
    assert m["status"] == "completed"
