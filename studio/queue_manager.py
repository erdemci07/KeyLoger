"""Thread-safe persistent render queue for MinikFistik Studio."""

from __future__ import annotations

import heapq
import json
import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class JobStatus(str, Enum):
    PENDING = "PENDING"
    PREPARING = "PREPARING"
    QUEUED = "QUEUED"
    RENDERING = "RENDERING"
    MERGING = "MERGING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATUSES = {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED}
RUNNING_STATUSES = {
    JobStatus.PREPARING,
    JobStatus.QUEUED,
    JobStatus.RENDERING,
    JobStatus.MERGING,
}


@dataclass
class RenderJob:
    job_id: str
    episode_id: str
    scene_number: int
    priority: int = 0
    status: JobStatus = JobStatus.PENDING
    workflow_path: Optional[str] = None
    input_image: Optional[str] = None
    prompt: str = ""
    negative_prompt: str = ""
    created_at: float = 0.0
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    retry_count: int = 0
    output_path: Optional[str] = None
    error_message: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.job_id:
            self.job_id = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = time.time()
        if not isinstance(self.status, JobStatus):
            self.status = JobStatus(str(self.status))

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RenderJob":
        clean = dict(data)
        clean["status"] = JobStatus(clean.get("status", JobStatus.PENDING.value))
        return cls(**clean)


class QueueManager:
    """Persistent priority queue with stable ordering and RLock protection."""

    def __init__(
        self,
        persistence_path: str | Path = "runtime/queue.json",
        auto_load: bool = True,
    ) -> None:
        self.persistence_path = Path(persistence_path)
        self._lock = threading.RLock()
        self._jobs: Dict[str, RenderJob] = {}
        self._sequence: Dict[str, int] = {}
        self._next_sequence = 0
        self._heap: List[tuple[int, int, str]] = []
        if auto_load:
            self.load()

    def enqueue(self, job: RenderJob) -> RenderJob:
        with self._lock:
            if job.job_id in self._jobs:
                raise ValueError(f"job already exists: {job.job_id}")
            job.status = JobStatus.PENDING
            job.created_at = job.created_at or time.time()
            self._jobs[job.job_id] = job
            self._sequence[job.job_id] = self._next_sequence
            self._next_sequence += 1
            self._push(job)
            self.save()
            return job

    def dequeue(self) -> Optional[RenderJob]:
        with self._lock:
            while self._heap:
                _priority, _seq, job_id = heapq.heappop(self._heap)
                job = self._jobs.get(job_id)
                if job and job.status == JobStatus.PENDING:
                    job.status = JobStatus.QUEUED
                    self.save()
                    return job
            return None

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status in TERMINAL_STATUSES:
                return False
            job.status = JobStatus.CANCELLED
            job.finished_at = time.time()
            self.save()
            return True

    def retry(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status == JobStatus.COMPLETED:
                return False
            job.status = JobStatus.PENDING
            job.started_at = None
            job.finished_at = None
            job.error_message = None
            self._push(job)
            self.save()
            return True

    def update_status(
        self, job_id: str, status: JobStatus, **fields: Any
    ) -> Optional[RenderJob]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            job.status = JobStatus(status)
            for key, value in fields.items():
                if hasattr(job, key):
                    setattr(job, key, value)
            if job.status == JobStatus.PENDING:
                self._push(job)
            self.save()
            return job

    def get(self, job_id: str) -> Optional[RenderJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self) -> List[RenderJob]:
        with self._lock:
            return sorted(
                self._jobs.values(), key=lambda j: self._sequence.get(j.job_id, 0)
            )

    def pending_count(self) -> int:
        return self._count(JobStatus.PENDING)

    def running_count(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.status in RUNNING_STATUSES)

    def completed_count(self) -> int:
        return self._count(JobStatus.COMPLETED)

    def failed_count(self) -> int:
        return self._count(JobStatus.FAILED)

    def clear_completed(self) -> int:
        with self._lock:
            ids = [
                jid
                for jid, job in self._jobs.items()
                if job.status == JobStatus.COMPLETED
            ]
            for jid in ids:
                self._jobs.pop(jid, None)
                self._sequence.pop(jid, None)
            self.save()
            return len(ids)

    def load(self) -> None:
        with self._lock:
            if not self.persistence_path.exists():
                return
            try:
                payload = json.loads(self.persistence_path.read_text(encoding="utf-8"))
                jobs = payload.get("jobs", [])
            except (OSError, json.JSONDecodeError, TypeError):
                corrupt = self.persistence_path.with_suffix(
                    self.persistence_path.suffix + ".corrupt"
                )
                try:
                    os.replace(self.persistence_path, corrupt)
                except OSError:
                    pass
                return
            self._jobs.clear()
            self._sequence.clear()
            self._heap.clear()
            self._next_sequence = int(payload.get("next_sequence", 0))
            for item in jobs:
                job = RenderJob.from_dict(item["job"] if "job" in item else item)
                seq = (
                    int(item.get("sequence", self._next_sequence))
                    if isinstance(item, dict)
                    else self._next_sequence
                )
                if job.status in RUNNING_STATUSES:
                    job.status = JobStatus.PENDING
                    job.started_at = None
                self._jobs[job.job_id] = job
                self._sequence[job.job_id] = seq
                self._next_sequence = max(self._next_sequence, seq + 1)
                if job.status == JobStatus.PENDING:
                    self._push(job)

    def save(self) -> None:
        with self._lock:
            self.persistence_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "next_sequence": self._next_sequence,
                "jobs": [
                    {"sequence": self._sequence[j.job_id], "job": j.to_dict()}
                    for j in self.list_jobs()
                ],
            }
            tmp = self.persistence_path.with_suffix(
                self.persistence_path.suffix + ".tmp"
            )
            tmp.write_text(
                json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8"
            )
            os.replace(tmp, self.persistence_path)

    def _push(self, job: RenderJob) -> None:
        heapq.heappush(
            self._heap, (-int(job.priority), self._sequence[job.job_id], job.job_id)
        )

    def _count(self, status: JobStatus) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.status == status)
