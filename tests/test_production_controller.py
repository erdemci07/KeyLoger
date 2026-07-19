from pathlib import Path
from studio.integration.contracts import EpisodeRequest
from studio.production import ProductionController, ProductionMode, ProductionOptions


def test_mock_episode(tmp_path):
    c = ProductionController(runtime_directory=tmp_path)
    r = c.produce_episode(
        EpisodeRequest(
            "e1", "Title", "math", scene_count=2, dry_run=False, mock_mode=True
        ),
        ProductionOptions(mode=ProductionMode.MOCK),
    )
    assert r.status.value == "completed"
    assert c.get_progress("e1") == 100.0
    assert Path(r.manifest_path).exists()
    assert c.get_manifest("e1")["stage_history"][-1] == "completed"


def test_callbacks_isolated(tmp_path):
    c = ProductionController(runtime_directory=tmp_path)
    seen = []
    c.register_callback(lambda e: (_ for _ in ()).throw(RuntimeError("boom")))
    c.register_callback(lambda e: seen.append(e.type))
    c.produce_episode(
        EpisodeRequest("e2", "Title", "math"),
        ProductionOptions(mode=ProductionMode.DRY_RUN),
    )
    assert "episode_completed" in seen
