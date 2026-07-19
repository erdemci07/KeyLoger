from studio.audio.normalizer import AudioNormalizer, write_wav, duration
from studio.audio.models import NormalizationSettings


def test_normalization_and_silence_trimming(tmp_path):
    p = tmp_path / "in.wav"
    o = tmp_path / "out.wav"
    write_wav(p, b"\0\0" * 1000 + b"\x01\x10" * 1000 + b"\0\0" * 1000, 22050)
    AudioNormalizer().normalize_file(p, o, NormalizationSettings(trim_silence=True))
    assert o.exists() and duration(o) < duration(p)
