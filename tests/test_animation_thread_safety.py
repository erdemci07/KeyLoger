from concurrent.futures import ThreadPoolExecutor
from studio.animation import AnimationEngine


def test_registry_thread_safety(tmp_path):
    e = AnimationEngine(output_directory=tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: e.list_providers()[0], range(8))) == ["mock"] * 8
