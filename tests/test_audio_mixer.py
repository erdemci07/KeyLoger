from studio.audio.mixer import AudioMixer
from studio.audio.normalizer import write_wav, duration
from studio.audio.timeline import AudioTimeline, AudioTrack, TimelineEvent


def test_mixer_places_dialogue_and_ambience(tmp_path):
    d = tmp_path / "d.wav"
    a = tmp_path / "a.wav"
    out = tmp_path / "out.wav"
    write_wav(d, b"\x01\x10" * 22050, 22050)
    write_wav(a, b"\x01\x05" * 44100, 22050)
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
                events=(TimelineEvent("d", "dialogue", "dialogue", 0, 1, str(d)),),
            ),
            AudioTrack(
                "ambience",
                "ambience",
                events=(TimelineEvent("a", "ambience", "ambience", 0, 2, str(a)),),
            ),
        ),
    )
    AudioMixer().mix_timeline(tl, out)
    assert duration(out) == 2
