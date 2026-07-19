import pytest
from studio.production.manifest import atomic_write_json, load_manifest
from studio.production import ManifestError


def test_manifest_corruption(tmp_path):
    p = tmp_path / "manifest.json"
    atomic_write_json(p, {"schema_version": "1.0", "episode_id": "e"})
    assert load_manifest(p)["episode_id"] == "e"
    p.write_text("{bad")
    with pytest.raises(ManifestError):
        load_manifest(p)
