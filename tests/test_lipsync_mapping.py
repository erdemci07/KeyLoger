from studio.animation.adapters import audio_timeline_to_lipsync_tracks
from studio.audio.timeline import AudioTimeline, AudioTrack, TimelineEvent


def test_lipsync_mapping():
    tl = AudioTimeline(
        "t",
        "e",
        1,
        0,
        2,
        tracks=(
            AudioTrack(
                "dialogue",
                "dialogue",
                0,
                2,
                (TimelineEvent("x", "dialogue", "dialogue", 0, 1, speaker="s"),),
            ),
        ),
    )
    assert audio_timeline_to_lipsync_tracks(tl, {"s": "c"})[0]["character_id"] == "c"
