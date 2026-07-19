"""Background render scheduler for MinikFistik Studio."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from .queue_manager import JobStatus, QueueManager, RenderJob


class InvalidWorkflowError(Exception):
    """Raised for non-transient workflow validation failures."""


class RenderScheduler:
    """Consumes QueueManager jobs and executes them through studio engines."""

    BACKOFF_SECONDS = (5, 15, 30)

    def __init__(
        self,
        queue_manager: QueueManager,
        workflow_engine: Any,
        progress_engine: Any,
        asset_manager: Any,
        idle_sleep: float = 1.0,
    ) -> None:
        self.queue_manager = queue_manager
        self.workflow_engine = workflow_engine
        self.progress_engine = progress_engine
        self.asset_manager = asset_manager
        self.idle_sleep = idle_sleep
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._current_job_id: Optional[str] = None
        self._durations: list[float] = []
        self._lock = threading.RLock()

    def start(self) -> None:
        with self._lock:
            if self._worker and self._worker.is_alive():
                return
            self._stop_event.clear()
            self._worker = threading.Thread(
                target=self.run_forever, name="RenderScheduler", daemon=True
            )
            self._worker.start()

    def stop(self, timeout: Optional[float] = None) -> None:
        self._stop_event.set()
        worker = self._worker
        if worker:
            worker.join(timeout=timeout)

    def cancel(self, job_id: str) -> bool:
        return self.queue_manager.cancel(job_id)

    def run_forever(self) -> None:
        while not self._stop_event.is_set():
            did_work = self.run_once()
            if not did_work:
                self._stop_event.wait(self.idle_sleep)

    def run_once(self) -> bool:
        job = self.queue_manager.dequeue()
        if job is None:
            return False
        self._execute_with_retries(job)
        return True

    def metrics(self) -> Dict[str, Any]:
        jobs = self.queue_manager.list_jobs()
        avg_duration = (
            sum(self._durations) / len(self._durations) if self._durations else 0.0
        )
        avg_retry = sum(j.retry_count for j in jobs) / len(jobs) if jobs else 0.0
        queue_size = (
            self.queue_manager.pending_count() + self.queue_manager.running_count()
        )
        eta = queue_size * avg_duration if avg_duration else None
        return {
            "current_render": self._current_job_id,
            "current_queue": jobs,
            "average_render_duration": avg_duration,
            "average_retry_count": avg_retry,
            "queue_size": queue_size,
            "total_completed": self.queue_manager.completed_count(),
            "total_failed": self.queue_manager.failed_count(),
            "eta": eta,
        }

    def _execute_with_retries(self, job: RenderJob) -> None:
        while True:
            if job.status == JobStatus.CANCELLED:
                return
            started = time.time()
            self._current_job_id = job.job_id
            self.queue_manager.update_status(
                job.job_id, JobStatus.PREPARING, started_at=started, error_message=None
            )
            self._notify("job_started", job)
            try:
                output = self._submit(job)
                latest = self.queue_manager.get(job.job_id)
                if latest and latest.status == JobStatus.CANCELLED:
                    self._notify("job_cancelled", job)
                    return
                stored = self._store_output(job, output)
                finished = time.time()
                self._durations.append(finished - started)
                latest = self.queue_manager.get(job.job_id)
                if latest and latest.status == JobStatus.CANCELLED:
                    self._notify("job_cancelled", job)
                    return
                self.queue_manager.update_status(
                    job.job_id,
                    JobStatus.COMPLETED,
                    output_path=stored,
                    finished_at=finished,
                )
                self._notify("job_completed", job, output_path=stored)
                return
            except (
                Exception
            ) as exc:  # scheduler intentionally classifies engine exceptions centrally
                transient = self._is_transient(exc)
                invalid = self._is_invalid_workflow(exc)
                if invalid or not transient or job.retry_count >= 3 or self.queue_manager.get(job.job_id).status == JobStatus.CANCELLED:  # type: ignore[union-attr]
                    self.queue_manager.update_status(job.job_id, JobStatus.FAILED if self.queue_manager.get(job.job_id).status != JobStatus.CANCELLED else JobStatus.CANCELLED, finished_at=time.time(), error_message=str(exc))  # type: ignore[union-attr]
                    self._notify("job_failed", job, error_message=str(exc))
                    return
                delay = self.BACKOFF_SECONDS[job.retry_count]
                job.retry_count += 1
                self.queue_manager.update_status(
                    job.job_id,
                    JobStatus.PENDING,
                    retry_count=job.retry_count,
                    error_message=str(exc),
                )
                self._notify("job_retry", job, error_message=str(exc), retry_in=delay)
                self._sleep_backoff(delay)
            finally:
                self._current_job_id = None

    def _submit(self, job: RenderJob) -> Any:
        self.queue_manager.update_status(job.job_id, JobStatus.RENDERING)
        if hasattr(self.workflow_engine, "render"):
            return self.workflow_engine.render(job)
        if hasattr(self.workflow_engine, "submit"):
            return self.workflow_engine.submit(job)
        if hasattr(self.workflow_engine, "run"):
            return self.workflow_engine.run(job)
        raise RuntimeError("WorkflowEngine has no render, submit, or run method")

    def _store_output(self, job: RenderJob, output: Any) -> str:
        self.queue_manager.update_status(job.job_id, JobStatus.MERGING)
        if hasattr(self.asset_manager, "store_render_output"):
            return str(self.asset_manager.store_render_output(job, output))
        if hasattr(self.asset_manager, "store_output"):
            return str(self.asset_manager.store_output(job, output))
        return (
            str(output)
            if output is not None
            else str(Path("runtime") / "outputs" / job.job_id)
        )

    def _notify(self, event: str, job: RenderJob, **data: Any) -> None:
        if hasattr(self.progress_engine, "update"):
            self.progress_engine.update(event, job, **data)
        elif hasattr(self.progress_engine, "notify"):
            self.progress_engine.notify(event, job, **data)

    def _sleep_backoff(self, seconds: float) -> None:
        self._stop_event.wait(seconds)

    @staticmethod
    def _is_invalid_workflow(exc: Exception) -> bool:
        name = exc.__class__.__name__.lower()
        message = str(exc).lower()
        return (
            isinstance(exc, InvalidWorkflowError)
            or "invalid workflow" in message
            or "workflow validation" in message
            or "invalidworkflow" in name
        )

    def _is_transient(self, exc: Exception) -> bool:
        message = str(exc).lower()
        name = exc.__class__.__name__.lower()
        return any(
            token in message or token in name
            for token in (
                "timeout",
                "temporary",
                "transient",
                "connection",
                "rate",
                "busy",
                "unavailable",
            )
        )
