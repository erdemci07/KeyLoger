import json
from studio.export.metadata import MetadataEngine
from studio.integration.contracts import PipelineStatus, ScenePipelineResult


def test_metadata_contains_episode_fields(tmp_path):
    scene = ScenePipelineResult(
        "e",
        "s1",
        1,
        PipelineStatus.COMPLETED,
        1.5,
        video_output_path="v",
        audio_output_path="a",
        metadata={"characters": ["A"], "topics": ["T"], "vocabulary": ["V"]},
    )
    p = MetadataEngine().write(
        MetadataEngine().generate("e", "Title", [scene], 1.5, {"video": "mock"}),
        tmp_path,
    )
    data = json.loads(open(p).read())
    assert (
        data["episode_id"] == "e"
        and data["scene_count"] == 1
        and data["characters"] == ["A"]
    )
