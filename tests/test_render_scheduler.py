from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import time

from studio.queue_manager import JobStatus, QueueManager, RenderJob
from studio.render_scheduler import InvalidWorkflowError, RenderScheduler


class Progress:
    def __init__(self): self.events = []
    def update(self, event, job, **data): self.events.append((event, job.job_id, data))


class Assets:
    def store_render_output(self, job, output): return f"stored/{job.job_id}/{output}"


def job(job_id="j"):
    return RenderJob(job_id=job_id, episode_id="ep", scene_number=1)


def test_scheduler_loop_completes_and_eta(tmp_path):
    class Engine:
        def render(self, job): return "out.png"
    q = QueueManager(tmp_path / "q.json")
    q.enqueue(job())
    s = RenderScheduler(q, Engine(), Progress(), Assets(), idle_sleep=0.01)
    assert s.run_once()
    assert q.get("j").status == JobStatus.COMPLETED
    m = s.metrics()
    assert m["total_completed"] == 1
    assert m["average_render_duration"] >= 0
    assert m["eta"] == 0 or m["eta"] is None


def test_retry_transient_then_success(tmp_path):
    class Engine:
        def __init__(self): self.calls = 0
        def render(self, job):
            self.calls += 1
            if self.calls < 2: raise TimeoutError("temporary timeout")
            return "ok"
    q = QueueManager(tmp_path / "q.json")
    q.enqueue(job())
    s = RenderScheduler(q, Engine(), Progress(), Assets())
    s.BACKOFF_SECONDS = (0, 0, 0)
    s.run_once()
    assert q.get("j").status == JobStatus.COMPLETED
    assert q.get("j").retry_count == 1


def test_invalid_workflow_not_retried(tmp_path):
    class Engine:
        def __init__(self): self.calls = 0
        def render(self, job):
            self.calls += 1
            raise InvalidWorkflowError("invalid workflow")
    engine = Engine(); q = QueueManager(tmp_path / "q.json"); q.enqueue(job())
    s = RenderScheduler(q, engine, Progress(), Assets())
    s.run_once()
    assert engine.calls == 1
    assert q.get("j").status == JobStatus.FAILED


def test_cancel_rendering_finishes_current_request(tmp_path):
    class Engine:
        def __init__(self, scheduler): self.scheduler = scheduler
        def render(self, job):
            self.scheduler.cancel(job.job_id)
            return "ok"
    q = QueueManager(tmp_path / "q.json"); q.enqueue(job())
    s = RenderScheduler(q, None, Progress(), Assets())
    s.workflow_engine = Engine(s)
    s.run_once()
    assert q.get("j").status == JobStatus.CANCELLED


def test_background_start_stop_idle(tmp_path):
    q = QueueManager(tmp_path / "q.json")
    s = RenderScheduler(q, object(), Progress(), Assets(), idle_sleep=0.01)
    s.start(); time.sleep(0.03); s.stop(timeout=1)
    assert not s._worker.is_alive()
