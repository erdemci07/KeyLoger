# Architecture

## Progress Engine

The Progress Engine (`studio.progress.ProgressEngine`) provides backend-neutral progress tracking for episode generation. It records the active stage, status message, current scene, completed and failed scene counts, scene progress, overall progress, elapsed time, ETA, completion state, error details, and optional output path.

Lifecycle updates are made as generation starts, planning/storyboard work begins, video rendering starts, each scene starts and reports progress, scenes complete or fail, merging starts, and the episode completes or fails. The current Gradio interface can poll `studio.progress.get_progress_snapshot()` to retrieve the latest state without changing existing UI callbacks.

Snapshots are JSON-serializable dictionaries containing fields such as `stage`, `message`, `current_scene`, `total_scenes`, `completed_scenes`, `failed_scenes`, `overall_percent`, `scene_percent`, `elapsed_seconds`, `estimated_remaining_seconds`, `eta_text`, `is_running`, `is_completed`, `has_error`, `error_message`, and `output_path`.

Progress is persisted to `runtime/progress.json`. The directory is created automatically, writes are atomic via a temporary file and `os.replace`, and corrupted progress files are ignored safely during loading. Existing completed or stale progress loaded in a new process is never marked as running.

All public state-changing methods and snapshot reads are protected by `threading.RLock`, making the engine safe for concurrent generation callbacks and UI polling within the same process.
