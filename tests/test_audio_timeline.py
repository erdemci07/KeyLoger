import pytest
from studio.audio.timeline import AudioTimeline, AudioTrack, TimelineEvent
from studio.audio.exceptions import AudioTimelineError


def test_timeline_order_validation_and_overlap():
    ev = (
        TimelineEvent("b", "dialogue", "dialogue", 1, 2),
        TimelineEvent("a", "dialogue", "dialogue", 0, 1.5),
    )
    tl = AudioTimeline(
        "t", "e", 1, 0, 3, tracks=(AudioTrack("dialogue", "dialogue", 0, 3, ev),)
    )
    assert [e.event_id for e in tl.ordered_events()] == ["a", "b"]
    assert tl.detect_overlaps()
    with pytest.raises(AudioTimelineError):
        tl.validate(allow_overlaps=False)


def test_timeline_json_round_trip(tmp_path):
    tl = AudioTimeline(
        "t", "e", 1, 0, 1, tracks=(AudioTrack("x", "dialogue", 0, 1, ()),)
    )
    p = tmp_path / "timeline.json"
    tl.export_json(p)
    assert AudioTimeline.load_json(p).to_dict() == tl.to_dict()
