"""In-memory render queue used by controllers and UI adapters."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Deque
from uuid import uuid4

from .progress import JobStatus, ProgressState


@dataclass(slots=True)
class StudioJob:
    """A queued unit of work for animation generation."""

    payload: dict[str, Any]
    job_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    progress: ProgressState = field(init=False)

    def __post_init__(self) -> None:
        self.progress = ProgressState(job_id=self.job_id, status=JobStatus.PENDING)


class StudioQueue:
    """FIFO queue abstraction for local or single-worker deployments."""

    def __init__(self) -> None:
        self._jobs: Deque[StudioJob] = deque()
        self._by_id: dict[str, StudioJob] = {}

    def enqueue(self, payload: dict[str, Any]) -> StudioJob:
        job = StudioJob(payload=payload)
        self._jobs.append(job)
        self._by_id[job.job_id] = job
        return job

    def dequeue(self) -> StudioJob | None:
        if not self._jobs:
            return None
        return self._jobs.popleft()

    def get(self, job_id: str) -> StudioJob | None:
        return self._by_id.get(job_id)

    def complete(self, job_id: str) -> None:
        if job := self._by_id.get(job_id):
            job.progress.update(
                status=JobStatus.COMPLETED, percent=100.0, message="Completed"
            )

    def fail(self, job_id: str, message: str) -> None:
        if job := self._by_id.get(job_id):
            job.progress.update(status=JobStatus.FAILED, message=message)

    def __len__(self) -> int:
        return len(self._jobs)
