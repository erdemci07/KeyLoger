from pathlib import Path
from tests.test_animation_engine import pkg
from studio.animation import AnimationEngine


def test_resume(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"v")
    e = AnimationEngine(output_directory=tmp_path / "a")
    first = e.animate_scene(pkg(), v)
    second = e.animate_scene(pkg(), v)
    assert (
        second.metadata["resumed"] is True and Path(first.animated_video_path).exists()
    )
