# MinikFistik Studio Architecture

MinikFistik Studio keeps the existing application UI and coordinates rendering through four backend services: `WorkflowEngine`, `ProgressEngine`, `AssetManager`, and the queue/scheduler layer.

## Queue lifecycle

`QueueManager` owns the durable render queue in `runtime/queue.json`. Each `RenderJob` moves through these states:

1. `PENDING` after enqueue or resume.
2. `PREPARING` when the scheduler starts job setup.
3. `QUEUED` when claimed from the priority queue.
4. `RENDERING` while `WorkflowEngine` is handling the ComfyUI request.
5. `MERGING` while output is handed to `AssetManager`.
6. `COMPLETED`, `FAILED`, or `CANCELLED` as terminal states.

Jobs are ordered by descending priority. Equal-priority jobs keep insertion order, so scene renders do not shuffle unexpectedly. All queue mutations are guarded by `threading.RLock` and are persisted immediately.

## Scheduler lifecycle

`RenderScheduler` runs in a background daemon thread. The worker calls `run_once()`, sleeps for one second when idle, and never busy-waits. For each job it:

1. Dequeues the next `PENDING` job.
2. Marks it as `PREPARING` and notifies `ProgressEngine`.
3. Submits it to `WorkflowEngine` using `render`, `submit`, or `run`.
4. Waits for the current ComfyUI request to return.
5. Stores outputs through `AssetManager`.
6. Updates queue state and progress events.

Cancellation is cooperative for active renders: the current ComfyUI request is allowed to finish, but the scheduler checks cancellation before storing or completing the job and keeps it `CANCELLED`.

## Retry policy

The scheduler retries transient failures up to three times. Transient errors are classified from exception type/name/message terms such as timeout, temporary, connection, busy, unavailable, and rate limiting. Backoff delays are:

- First retry: 5 seconds.
- Second retry: 15 seconds.
- Third retry: 30 seconds.

Invalid workflow errors are never retried. The scheduler treats `InvalidWorkflowError`, exception classes containing `InvalidWorkflow`, and messages containing `invalid workflow` or `workflow validation` as non-transient workflow failures.

## Persistence and resume

Queue persistence uses atomic writes: data is written to a temporary file and moved into place with `os.replace`. On application restart, `QueueManager` loads `runtime/queue.json`; jobs that were in non-terminal running states are reset to `PENDING` so rendering can continue automatically.

If the queue file is corrupted, loading fails safely. The bad file is moved to `queue.json.corrupt`, the in-memory queue starts empty, and the app can continue accepting new work.

## Metrics

`RenderScheduler.metrics()` exposes the current render, current queue, average render duration, average retry count, queue size, total completed, total failed, and ETA. ETA is derived from the remaining active queue size multiplied by observed average render duration.
