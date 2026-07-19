from studio.production import ProductionController


def test_shutdown_idempotent(tmp_path):
    c = ProductionController(runtime_directory=tmp_path)
    assert c.shutdown() is True
    assert c.shutdown() is True
