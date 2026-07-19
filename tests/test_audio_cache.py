from studio.audio.cache import AudioCache
from studio.audio.models import AudioRequest, AudioResult, AudioClip
from studio.audio.normalizer import write_wav


def test_cache_hit_miss_and_key_correctness(tmp_path):
    c = AudioCache(tmp_path)
    a = AudioRequest("hello", emotion="happy")
    b = AudioRequest("hello", emotion="sad")
    assert c.key_for("mock", a) != c.key_for("mock", b)
    key = c.key_for("mock", a)
    assert c.get(key) is None
    wav = tmp_path / "x.wav"
    write_wav(wav, b"\0\0" * 100, 22050)
    res = AudioResult(a, AudioClip("x", str(wav), 0.1, 22050))
    c.put(key, res, wav)
    assert c.get(key).clip.path.endswith("clip.wav")
    assert c.stats()["hits"] == 1


def test_cache_corruption_detection(tmp_path):
    c = AudioCache(tmp_path)
    req = AudioRequest("x")
    k = c.key_for("mock", req)
    d, m, w = c.paths(k)
    d.mkdir(parents=True)
    m.write_text("{bad")
    w.write_bytes(b"x")
    assert c.get(k) is None
    assert c.stats()["corruptions"] == 1
