"""Progress tracking abstractions for render jobs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable

ProgressCallback = Callable[["ProgressState"], None]


class JobStatus(str, Enum):
    """Known lifecycle states for studio jobs."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class ProgressState:
    """Mutable progress snapshot emitted by workflow execution."""

    job_id: str
    status: JobStatus = JobStatus.PENDING
    percent: float = 0.0
    message: str = "Waiting to start"
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def update(
        self,
        *,
        status: JobStatus | None = None,
        percent: float | None = None,
        message: str | None = None,
    ) -> "ProgressState":
        """Update this snapshot and clamp progress to a valid percentage."""

        if status is not None:
            self.status = status
        if percent is not None:
            self.percent = max(0.0, min(100.0, percent))
        if message is not None:
            self.message = message
        self.updated_at = datetime.now(timezone.utc)
        return self


class ProgressTracker:
    """Small observer utility used by UI and batch controllers."""

    def __init__(self, state: ProgressState) -> None:
        self.state = state
        self._callbacks: list[ProgressCallback] = []

    def subscribe(self, callback: ProgressCallback) -> None:
        self._callbacks.append(callback)

    def notify(self, **updates: object) -> ProgressState:
        state = self.state.update(**updates)  # type: ignore[arg-type]
        for callback in self._callbacks:
            callback(state)
        return state
