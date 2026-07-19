#!/usr/bin/env python
from __future__ import annotations
import sys
import tempfile
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.integration.contracts import EpisodeRequest
from studio.production import ProductionController, ProductionMode, ProductionOptions


def main():
    root = Path(tempfile.mkdtemp(prefix="production-smoke-"))
    controller = ProductionController(runtime_directory=root)
    request = EpisodeRequest(
        episode_id="smoke-episode",
        title="Counting With Fistik",
        topic="counting",
        scene_count=2,
        dry_run=False,
        mock_mode=True,
    )
    result = controller.produce_episode(
        request, ProductionOptions(mode=ProductionMode.MOCK, animation_enabled=True)
    )
    manifest = json.loads(Path(result.manifest_path).read_text())
    expected = [
        "created",
        "validating",
        "loading_memory",
        "planning",
        "storyboarding",
        "directing",
        "composing",
        "prompting",
        "queueing",
        "rendering_video",
        "generating_audio",
        "animating",
        "merging",
        "exporting",
        "finalizing",
        "completed",
    ]
    assert result.status.value == "completed", result.to_dict()
    assert manifest["stage_history"] == expected, manifest["stage_history"]
    assert manifest["progress"] == 100.0
    assert len(manifest["scene_states"]) == 2
    for scene in manifest["scene_states"].values():
        for key in ("video", "audio", "animation"):
            assert (
                scene["outputs"].get(key) and Path(scene["outputs"][key]).exists()
            ), scene
    for path in manifest["export_outputs"].values():
        assert Path(path).exists(), path
    assert Path(result.manifest_path).exists()
    print(
        f"Production smoke passed: {result.episode_id} scenes={len(result.scene_results)} progress={result.progress}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
