"""Application controller that coordinates queue, assets, and workflows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .asset_manager import AssetManager
from .config import StudioConfig
from .logger import configure_logging, get_logger
from .progress import JobStatus, ProgressTracker
from .queue import StudioJob, StudioQueue
from .workflow import ComfyWorkflow, WorkflowRequest, WorkflowResult, WorkflowRunner


@dataclass(slots=True)
class StudioServices:
    """Container for replaceable studio service implementations."""

    queue: StudioQueue
    assets: AssetManager
    workflow: WorkflowRunner


class StudioController:
    """High-level façade for Gradio, CLI, and future automation agents.

    The controller is intentionally small: Audio Engine, Lip Sync, and AI
    Director services can be added beside the workflow runner without pushing
    orchestration logic back into UI modules.
    """

    def __init__(
        self, config: StudioConfig | None = None, services: StudioServices | None = None
    ) -> None:
        self.config = config or StudioConfig.from_env()
        configure_logging(self.config.log_level, self.config.output_dir / "studio.log")
        self.logger = get_logger("controller")
        self.config.ensure_directories()
        self.services = services or StudioServices(
            queue=StudioQueue(),
            assets=AssetManager(self.config.asset_dir),
            workflow=ComfyWorkflow(self.config),
        )
        self.services.assets.ensure_ready()

    def submit_episode(self, prompt: str, **metadata: Any) -> StudioJob:
        """Queue an episode request and return its job handle."""

        job = self.services.queue.enqueue({"prompt": prompt, "metadata": metadata})
        self.logger.info("Queued episode job %s", job.job_id)
        return job

    def run_next(self) -> WorkflowResult | None:
        """Run the next queued job synchronously.

        This preserves local single-worker behavior while leaving room for a
        background worker or distributed queue later.
        """

        job = self.services.queue.dequeue()
        if job is None:
            self.logger.info("No queued studio jobs")
            return None

        tracker = ProgressTracker(job.progress)
        request = WorkflowRequest(
            prompt=str(job.payload["prompt"]),
            metadata=dict(job.payload.get("metadata", {})),
        )
        try:
            result = self.services.workflow.run(request, tracker)
        except Exception as exc:
            self.services.queue.fail(job.job_id, str(exc))
            self.logger.exception("Studio job %s failed", job.job_id)
            raise

        job.progress.update(
            status=JobStatus.COMPLETED, percent=100.0, message="Completed"
        )
        self.logger.info("Studio job %s completed", job.job_id)
        return result
