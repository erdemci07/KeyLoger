#!/usr/bin/env python3
"""Run a no-network, no-GPU smoke test of the integration pipeline."""

# ruff: noqa: E402

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.integration import (
    EpisodeRequest,
    PipelineStatus,
    StudioPipeline,
)  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="minikfistik_pipeline_") as tmp:
        pipeline = StudioPipeline(
            runtime_directory=Path(tmp), dry_run=True, mock_mode=True
        )
        result = pipeline.run_episode_pipeline(
            EpisodeRequest(
                "smoke_episode",
                "Counting With Fistik",
                "numbers",
                scene_count=2,
                output_directory=Path(tmp),
            )
        )
        print(
            f"episode_id={result.episode_id} status={result.status.value} scenes={len(result.scene_results)} manifest={result.manifest_path}"
        )
        for scene in result.scene_results:
            print(
                f"scene={scene.scene_number} video={scene.video_output_path} audio={scene.audio_output_path}"
            )
        return (
            0
            if result.status == PipelineStatus.COMPLETED
            and len(result.scene_results) == 2
            else 1
        )


if __name__ == "__main__":
    raise SystemExit(main())
