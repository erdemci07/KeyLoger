from studio.production import ProductionController


def test_health(tmp_path):
    h = ProductionController(runtime_directory=tmp_path).health_check()
    assert h["ok"] and "video_engine" in h and "manifest_storage" in h
