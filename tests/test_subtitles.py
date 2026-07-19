from studio.export.subtitle import SubtitleEngine
from studio.integration.contracts import PipelineStatus, ScenePipelineResult


def test_subtitle_engine_writes_srt_vtt_json(tmp_path):
    scene = ScenePipelineResult(
        "e",
        "s1",
        1,
        PipelineStatus.COMPLETED,
        2.0,
        video_output_path="v",
        audio_output_path="a",
        metadata={"subtitle": "Hello"},
    )
    paths = SubtitleEngine().write(SubtitleEngine().collect_cues([scene]), tmp_path)
    assert "00:00:00,000 --> 00:00:02,000" in (tmp_path / "episode.srt").read_text()
    assert (tmp_path / "episode.vtt").read_text().startswith("WEBVTT")
    assert paths["json"].endswith("subtitles.json")
