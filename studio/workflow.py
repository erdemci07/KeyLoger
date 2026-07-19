"""Workflow contracts for ComfyUI/Wan video generation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .config import StudioConfig
from .logger import get_logger
from .progress import JobStatus, ProgressTracker


@dataclass(slots=True)
class WorkflowRequest:
    """Input data required to run an image-to-video workflow."""

    prompt: str
    image_path: Path | None = None
    duration_seconds: int = 90
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class WorkflowResult:
    """Output data produced by a workflow run."""

    output_path: Path | None
    metadata: dict[str, Any] = field(default_factory=dict)


class WorkflowRunner(Protocol):
    """Protocol for current and future generation backends."""

    def run(
        self, request: WorkflowRequest, tracker: ProgressTracker | None = None
    ) -> WorkflowResult:
        """Execute a workflow request."""


class ComfyWorkflow:
    """Thin workflow façade for the current ComfyUI-based pipeline.

    This class deliberately avoids embedding legacy episode logic. Existing
    scripts can call into it as they are migrated from monolithic files.
    """

    def __init__(self, config: StudioConfig) -> None:
        self.config = config
        self.logger = get_logger("workflow")

    def run(
        self, request: WorkflowRequest, tracker: ProgressTracker | None = None
    ) -> WorkflowResult:
        if tracker:
            tracker.notify(
                status=JobStatus.RUNNING, percent=5.0, message="Workflow started"
            )

        self.logger.info(
            "Prepared workflow request for model=%s duration=%ss",
            self.config.model_name,
            request.duration_seconds,
        )

        if tracker:
            tracker.notify(
                status=JobStatus.COMPLETED, percent=100.0, message="Workflow prepared"
            )

        return WorkflowResult(
            output_path=None,
            metadata={
                "comfyui_url": self.config.comfyui_url,
                "model_name": self.config.model_name,
                "prompt": request.prompt,
            },
        )
