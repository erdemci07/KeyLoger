"""Configuration primitives for the local AI animation studio."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class StudioConfig:
    """Runtime configuration shared by studio services.

    The defaults intentionally mirror a local-first setup while keeping all
    paths configurable for Vast.ai workers and future production deployments.
    """

    project_root: Path = field(default_factory=lambda: Path.cwd())
    comfyui_url: str = "http://127.0.0.1:8188"
    model_name: str = "Wan 2.2 I2V 14B"
    output_dir: Path = field(default_factory=lambda: Path("outputs"))
    asset_dir: Path = field(default_factory=lambda: Path("assets"))
    log_level: str = "INFO"
    ffmpeg_path: str = "ffmpeg"
    max_concurrent_jobs: int = 1

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "StudioConfig":
        """Build configuration from environment variables.

        Existing scripts can opt in gradually without changing their call sites.
        """

        env = environ or os.environ
        project_root = Path(env.get("STUDIO_PROJECT_ROOT", Path.cwd()))
        return cls(
            project_root=project_root,
            comfyui_url=env.get("COMFYUI_URL", cls.comfyui_url),
            model_name=env.get("STUDIO_MODEL_NAME", cls.model_name),
            output_dir=Path(env.get("STUDIO_OUTPUT_DIR", project_root / "outputs")),
            asset_dir=Path(env.get("STUDIO_ASSET_DIR", project_root / "assets")),
            log_level=env.get("STUDIO_LOG_LEVEL", cls.log_level),
            ffmpeg_path=env.get("FFMPEG_PATH", cls.ffmpeg_path),
            max_concurrent_jobs=int(env.get("STUDIO_MAX_CONCURRENT_JOBS", "1")),
        )

    def ensure_directories(self) -> None:
        """Create runtime directories used by the pipeline."""

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.asset_dir.mkdir(parents=True, exist_ok=True)
