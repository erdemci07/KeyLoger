from studio.animation.cache import AnimationCache


def test_cache_hit_miss(tmp_path):
    c = AnimationCache(tmp_path)
    k = c.key({"a": 1})
    assert c.get(k) is None
    out = tmp_path / "o.mp4"
    out.write_bytes(b"x")
    c.put(k, out, {})
    assert c.get(k).exists()
    assert c.stats()["hits"] == 1
