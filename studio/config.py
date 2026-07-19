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
    audio_default_provider: str = "mock"
    audio_sample_rate: int = 22050
    audio_channels: int = 1
    audio_output_format: str = "wav"
    audio_cache_directory: Path = field(
        default_factory=lambda: Path("runtime/audio_cache")
    )
    audio_output_directory: Path = field(default_factory=lambda: Path("runtime/audio"))
    audio_normalization: bool = True
    audio_music_gain: float = 0.35
    audio_ambience_gain: float = 0.25
    audio_dialogue_gain: float = 1.0
    audio_ducking_amount: float = 0.5
    audio_provider_retry_count: int = 1
    audio_provider_options: dict[str, dict[str, str]] = field(default_factory=dict)

    production_runtime_directory: Path = field(
        default_factory=lambda: Path("runtime/production")
    )
    default_production_mode: str = "dry_run"
    manifest_schema_version: str = "1.0"
    continue_on_optional_failure: bool = True
    subtitles_enabled: bool = True
    thumbnail_enabled: bool = True
    strict_final_validation: bool = True
    maximum_parallel_scenes: int = 1
    stage_weights: dict[str, int] = field(
        default_factory=lambda: {
            "validation": 2,
            "memory": 3,
            "planning": 5,
            "storyboard": 5,
            "direction": 5,
            "composition": 5,
            "prompting": 5,
            "video": 35,
            "audio": 15,
            "animation": 10,
            "merge_export": 8,
            "finalization": 2,
        }
    )
    retry_policy: dict[str, object] = field(default_factory=dict)
    pause_poll_interval: float = 0.2
    cancellation_timeout: float = 5.0
    health_check_timeout: float = 5.0
    save_memory_after_completion: bool = True
    pipeline_runtime_directory: Path = field(
        default_factory=lambda: Path("runtime/pipeline")
    )
    pipeline_manifest_directory: Path = field(
        default_factory=lambda: Path("runtime/pipeline")
    )
    pipeline_dry_run: bool = True
    pipeline_mock_mode: bool = True
    pipeline_continue_on_optional_failure: bool = True
    pipeline_max_scene_retries: int = 1
    pipeline_validate_outputs: bool = False
    pipeline_strict_contracts: bool = True
    animation_enabled: bool = False
    default_animation_provider: str = "mock"
    strict_lipsync: bool = True
    enable_blinking: bool = True
    enable_breathing: bool = True
    enable_head_motion: bool = True
    enable_gestures: bool = True
    enable_gaze: bool = True
    enable_expressions: bool = True
    animation_cache_directory: Path = field(
        default_factory=lambda: Path("runtime/animation_cache")
    )
    animation_output_directory: Path = field(
        default_factory=lambda: Path("runtime/animation")
    )
    provider_retry_count: int = 1
    provider_timeout_seconds: float = 120.0
    duration_tolerance_seconds: float = 0.5
    deterministic_seed: int = 1337
    animation_provider_options: dict[str, dict[str, str]] = field(default_factory=dict)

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
            audio_default_provider=env.get(
                "STUDIO_AUDIO_DEFAULT_PROVIDER", cls.audio_default_provider
            ),
            audio_sample_rate=int(env.get("STUDIO_AUDIO_SAMPLE_RATE", "22050")),
            audio_channels=int(env.get("STUDIO_AUDIO_CHANNELS", "1")),
            audio_output_format=env.get(
                "STUDIO_AUDIO_OUTPUT_FORMAT", cls.audio_output_format
            ),
            audio_cache_directory=Path(
                env.get(
                    "STUDIO_AUDIO_CACHE_DIR", project_root / "runtime" / "audio_cache"
                )
            ),
            audio_output_directory=Path(
                env.get("STUDIO_AUDIO_OUTPUT_DIR", project_root / "runtime" / "audio")
            ),
            audio_normalization=env.get("STUDIO_AUDIO_NORMALIZATION", "1")
            not in {"0", "false", "False"},
            audio_music_gain=float(env.get("STUDIO_AUDIO_MUSIC_GAIN", "0.35")),
            audio_ambience_gain=float(env.get("STUDIO_AUDIO_AMBIENCE_GAIN", "0.25")),
            audio_dialogue_gain=float(env.get("STUDIO_AUDIO_DIALOGUE_GAIN", "1.0")),
            audio_ducking_amount=float(env.get("STUDIO_AUDIO_DUCKING_AMOUNT", "0.5")),
            audio_provider_retry_count=int(
                env.get("STUDIO_AUDIO_PROVIDER_RETRY_COUNT", "1")
            ),
            pipeline_runtime_directory=Path(
                env.get(
                    "STUDIO_PIPELINE_RUNTIME_DIR", project_root / "runtime" / "pipeline"
                )
            ),
            pipeline_manifest_directory=Path(
                env.get(
                    "STUDIO_PIPELINE_MANIFEST_DIR",
                    project_root / "runtime" / "pipeline",
                )
            ),
            pipeline_dry_run=env.get("STUDIO_PIPELINE_DRY_RUN", "1")
            not in {"0", "false", "False"},
            pipeline_mock_mode=env.get("STUDIO_PIPELINE_MOCK_MODE", "1")
            not in {"0", "false", "False"},
            pipeline_continue_on_optional_failure=env.get(
                "STUDIO_PIPELINE_CONTINUE_ON_OPTIONAL_FAILURE", "1"
            )
            not in {"0", "false", "False"},
            pipeline_max_scene_retries=int(
                env.get("STUDIO_PIPELINE_MAX_SCENE_RETRIES", "1")
            ),
            pipeline_validate_outputs=env.get("STUDIO_PIPELINE_VALIDATE_OUTPUTS", "0")
            in {"1", "true", "True"},
            pipeline_strict_contracts=env.get("STUDIO_PIPELINE_STRICT_CONTRACTS", "1")
            not in {"0", "false", "False"},
            animation_enabled=env.get("STUDIO_ANIMATION_ENABLED", "0")
            in {"1", "true", "True"},
            default_animation_provider=env.get(
                "STUDIO_DEFAULT_ANIMATION_PROVIDER", cls.default_animation_provider
            ),
            strict_lipsync=env.get("STUDIO_STRICT_LIPSYNC", "1")
            not in {"0", "false", "False"},
            enable_blinking=env.get("STUDIO_ENABLE_BLINKING", "1")
            not in {"0", "false", "False"},
            enable_breathing=env.get("STUDIO_ENABLE_BREATHING", "1")
            not in {"0", "false", "False"},
            enable_head_motion=env.get("STUDIO_ENABLE_HEAD_MOTION", "1")
            not in {"0", "false", "False"},
            enable_gestures=env.get("STUDIO_ENABLE_GESTURES", "1")
            not in {"0", "false", "False"},
            enable_gaze=env.get("STUDIO_ENABLE_GAZE", "1")
            not in {"0", "false", "False"},
            enable_expressions=env.get("STUDIO_ENABLE_EXPRESSIONS", "1")
            not in {"0", "false", "False"},
            animation_cache_directory=Path(
                env.get(
                    "STUDIO_ANIMATION_CACHE_DIR",
                    project_root / "runtime" / "animation_cache",
                )
            ),
            animation_output_directory=Path(
                env.get(
                    "STUDIO_ANIMATION_OUTPUT_DIR",
                    project_root / "runtime" / "animation",
                )
            ),
            provider_retry_count=int(
                env.get("STUDIO_ANIMATION_PROVIDER_RETRY_COUNT", "1")
            ),
            provider_timeout_seconds=float(
                env.get("STUDIO_ANIMATION_PROVIDER_TIMEOUT_SECONDS", "120")
            ),
            duration_tolerance_seconds=float(
                env.get("STUDIO_ANIMATION_DURATION_TOLERANCE_SECONDS", "0.5")
            ),
            deterministic_seed=int(
                env.get("STUDIO_ANIMATION_DETERMINISTIC_SEED", "1337")
            ),
        )

    def ensure_directories(self) -> None:
        """Create runtime directories used by the pipeline."""

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.asset_dir.mkdir(parents=True, exist_ok=True)
        self.audio_cache_directory.mkdir(parents=True, exist_ok=True)
        self.audio_output_directory.mkdir(parents=True, exist_ok=True)
        self.pipeline_runtime_directory.mkdir(parents=True, exist_ok=True)
        self.pipeline_manifest_directory.mkdir(parents=True, exist_ok=True)
        self.animation_cache_directory.mkdir(parents=True, exist_ok=True)
        self.animation_output_directory.mkdir(parents=True, exist_ok=True)
