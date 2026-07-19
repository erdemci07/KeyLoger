# Queue Manager and Render Scheduler Architecture

MinikFistik Studio keeps the existing UI intact and coordinates rendering through the backend services already used by the application: `WorkflowEngine`, `ProgressEngine`, and `AssetManager`. The queue/scheduler layer sits behind the controller so ComfyUI receives one controlled render request at a time.

## Queue lifecycle

`QueueManager` owns the durable render queue in `runtime/queue.json`. A `RenderJob` moves through these states:

1. `PENDING` after enqueue or restart resume.
2. `PREPARING` when scheduler setup begins.
3. `QUEUED` after the scheduler claims it from the priority queue.
4. `RENDERING` while `WorkflowEngine` handles the ComfyUI request.
5. `MERGING` while `AssetManager` stores or normalizes outputs.
6. `COMPLETED`, `FAILED`, or `CANCELLED` as terminal states.

Jobs are ordered by descending priority. Jobs with the same priority preserve insertion order to keep episode and scene batches deterministic. Queue mutation methods use `threading.RLock` and persist state after each successful change.

## Scheduler lifecycle

`RenderScheduler` runs as a background daemon worker. The loop calls `run_once()`, then sleeps for one second when no job is available, so it never busy-waits. For each job it:

1. Dequeues the next pending job.
2. Marks the job as preparing and notifies `ProgressEngine`.
3. Submits to `WorkflowEngine` using `render`, `submit`, or `run`, depending on the available engine API.
4. Waits for the current ComfyUI request to finish.
5. Stores output through `AssetManager`.
6. Updates progress and durable queue state.

Cancellation is cooperative for active renders. If a job is cancelled while ComfyUI is rendering, the current request is allowed to return, then the scheduler prevents output finalization/completion and leaves the job in `CANCELLED`.

## Retry policy

The scheduler retries transient failures up to three times. Backoff delays are 5 seconds, 15 seconds, and 30 seconds. Transient failures are classified by exception class/name/message terms such as timeout, temporary, transient, connection, rate, busy, and unavailable.

Invalid workflow failures are never retried. `InvalidWorkflowError`, exception class names containing `InvalidWorkflow`, and messages containing `invalid workflow` or `workflow validation` are treated as non-transient.

## Persistence and resume

Queue persistence uses atomic writes: the manager writes a temporary JSON file beside `runtime/queue.json`, then promotes it with `os.replace`. On application restart, unfinished running states are reset to `PENDING` so the scheduler can continue automatically.

If `runtime/queue.json` is corrupted, loading fails safely. The bad file is moved to `queue.json.corrupt`, the in-memory queue starts empty, and new renders can be accepted without crashing startup.

## Metrics

`RenderScheduler.metrics()` exposes the current render, current queue, average render duration, average retry count, queue size, total completed, total failed, and ETA. ETA is calculated from active queue size multiplied by observed average render duration.
