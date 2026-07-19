# ruff: noqa: E402
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.export import MergeEngine  # noqa: E402
from studio.integration.contracts import (
    ScenePipelineResult,
    PipelineStatus,
)  # noqa: E402


def main() -> None:
    root = Path("runtime/mock_export_inputs")
    root.mkdir(parents=True, exist_ok=True)
    scenes = []
    for i in range(1, 4):
        v = root / f"scene_{i:03d}.mp4"
        a = root / f"scene_{i:03d}.wav"
        v.write_bytes(b"video")
        a.write_bytes(b"audio")
        scenes.append(
            ScenePipelineResult(
                "mock_episode",
                f"mock_episode:scene:{i:03d}",
                i,
                PipelineStatus.COMPLETED,
                3.0,
                video_output_path=str(v),
                audio_output_path=str(a),
                metadata={
                    "subtitle": f"Mock subtitle {i}",
                    "title": f"Chapter {i}",
                    "characters": ["MinikFistik"],
                    "topics": ["export"],
                    "vocabulary": ["merge"],
                },
            )
        )
    manifest = MergeEngine().export_episode(
        "mock_episode", "Mock Export Episode", scenes=scenes, profile="youtube"
    )
    print(manifest["status"], manifest["artifacts"])


if __name__ == "__main__":
    main()
