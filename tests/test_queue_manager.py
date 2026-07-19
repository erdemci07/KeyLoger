from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import threading

from studio.queue_manager import JobStatus, QueueManager, RenderJob


def make_job(job_id, priority=0):
    return RenderJob(job_id=job_id, episode_id="ep", scene_number=1, priority=priority)


def test_priority_ordering_is_stable(tmp_path):
    q = QueueManager(tmp_path / "queue.json")
    q.enqueue(make_job("low", 1))
    q.enqueue(make_job("high", 10))
    q.enqueue(make_job("same-a", 5))
    q.enqueue(make_job("same-b", 5))
    assert [q.dequeue().job_id for _ in range(4)] == ["high", "same-a", "same-b", "low"]


def test_cancel_retry_counts_and_clear(tmp_path):
    q = QueueManager(tmp_path / "queue.json")
    q.enqueue(make_job("a"))
    assert q.cancel("a")
    assert q.get("a").status == JobStatus.CANCELLED
    assert q.retry("a")
    assert q.pending_count() == 1
    q.dequeue()
    q.update_status("a", JobStatus.COMPLETED)
    assert q.completed_count() == 1
    assert q.clear_completed() == 1
    assert q.get("a") is None


def test_persistence_resume_and_corruption(tmp_path):
    path = tmp_path / "queue.json"
    q = QueueManager(path)
    q.enqueue(make_job("a"))
    q.dequeue()
    q.update_status("a", JobStatus.RENDERING, started_at=1)
    resumed = QueueManager(path)
    assert resumed.get("a").status == JobStatus.PENDING
    path.write_text("not json")
    recovered = QueueManager(path)
    assert recovered.list_jobs() == []
    assert (tmp_path / "queue.json.corrupt").exists()


def test_thread_safety(tmp_path):
    q = QueueManager(tmp_path / "queue.json")
    def worker(start):
        for i in range(25):
            q.enqueue(make_job(f"{start}-{i}", i % 3))
    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    for thread in threads: thread.start()
    for thread in threads: thread.join()
    assert q.pending_count() == 100
