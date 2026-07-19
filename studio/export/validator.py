from __future__ import annotations
from pathlib import Path
from typing import Any
from .exceptions import ExportValidationError


class ExportValidator:
    def validate_episode(
        self, scenes: list[Any], require_files: bool = False
    ) -> list[str]:
        warnings = []
        if not scenes:
            raise ExportValidationError("No scenes supplied for export")
        nums = [int(getattr(s, "scene_number", i + 1)) for i, s in enumerate(scenes)]
        if nums != sorted(nums):
            raise ExportValidationError("Scene order is not deterministic")
        expected = list(range(min(nums), max(nums) + 1))
        if nums != expected:
            raise ExportValidationError(
                f"Missing scenes: expected {expected}, got {nums}"
            )
        for s in scenes:
            video = getattr(s, "animated_video_path", None) or getattr(
                s, "video_output_path", None
            )
            audio = getattr(s, "scene_wav_path", None) or getattr(
                s, "audio_output_path", None
            )
            if not video:
                raise ExportValidationError(
                    f"Missing animation/video for scene {getattr(s,'scene_number','?')}"
                )
            if not audio:
                raise ExportValidationError(
                    f"Missing audio for scene {getattr(s,'scene_number','?')}"
                )
            if require_files:
                if not Path(video).exists():
                    raise ExportValidationError(f"Missing video file: {video}")
                if not Path(audio).exists():
                    raise ExportValidationError(f"Missing audio file: {audio}")
            if (
                abs(
                    float(
                        getattr(s, "duration", getattr(s, "duration_seconds", 0)) or 0
                    )
                )
                <= 0
            ):
                warnings.append(
                    f"Scene {getattr(s,'scene_number','?')} has no duration metadata"
                )
        return warnings
