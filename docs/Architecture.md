# MinikFistik Studio Architecture

## Progress Engine

The Progress Engine (`studio.progress.ProgressEngine`) provides backend-neutral progress tracking for episode generation. It records the active stage, status message, current scene, completed and failed scene counts, scene progress, overall progress, elapsed time, ETA, completion state, error details, and optional output path.

Lifecycle updates are made as generation starts, planning/storyboard work begins, video rendering starts, each scene starts and reports progress, scenes complete or fail, merging starts, and the episode completes or fails. The current Gradio interface can poll `studio.progress.get_progress_snapshot()` to retrieve the latest state without changing existing UI callbacks.

Snapshots are JSON-serializable dictionaries containing fields such as `stage`, `message`, `current_scene`, `total_scenes`, `completed_scenes`, `failed_scenes`, `overall_percent`, `scene_percent`, `elapsed_seconds`, `estimated_remaining_seconds`, `eta_text`, `is_running`, `is_completed`, `has_error`, `error_message`, and `output_path`.

Progress is persisted to `runtime/progress.json`. The directory is created automatically, writes are atomic via a temporary file and `os.replace`, and corrupted progress files are ignored safely during loading. Existing completed or stale progress loaded in a new process is never marked as running.

All public state-changing methods and snapshot reads are protected by `threading.RLock`, making the engine safe for concurrent generation callbacks and UI polling within the same process.

## Memory Engine

The Memory Engine provides provider-independent long-term continuity for educational episodes. It is implemented without OpenAI or external AI dependencies and uses local JSON files plus lightweight token-overlap matching for topic similarity.

### Memory lifecycle

1. A completed episode is converted into an `EpisodeMemory` dataclass.
2. `MemoryEngine.save_episode()` creates an automatic backup of the current memory folder.
3. The episode JSON is written atomically to disk.
4. Cumulative global and statistics JSON files are regenerated.
5. Planner-facing queries read through the engine API, which uses an `RLock` and an mtime-aware cache.

### Episode storage

Episodes are stored under `memory/episodes/<episode_id>.json`. Each record includes the episode ID, topic, date, characters, learning goals, storyboard summary, introduced vocabulary, environment usage, camera usage, animations, duration, and scene-level dialogue history.

### Global memory

Global rollups are stored in `memory/global/memory.json`, while statistics are also mirrored in `memory/statistics/summary.json`. The rollup includes topic frequency, learning-goal frequency, character/environment/camera frequency, dialogue repetition percentage, vocabulary growth, average episode duration, and average scene duration.

### Planner integration

The Planner may query `MemoryEngine` before producing a new episode plan. Useful calls include `find_similar_topics()` to avoid reteaching the same topic, `find_known_vocabulary()` to scaffold vocabulary progression, `find_learning_progress()` to choose Beginner/Intermediate/Advanced pacing, and the repetition checks for dialogue, environments, and camera shots.

### Backup and restore

Backups are stored in `memory_backup/latest`. `backup()` copies the current memory tree, and `restore()` replaces active memory with a backup and clears cache state so subsequent reads reflect restored files.

## SceneComposer lifecycle

`SceneComposer` is the production-data assembly boundary between planning systems and rendering systems. It accepts a storyboard scene, a director plan, and character data, then returns a validated `ScenePackage` that is ready for a renderer or scheduler to consume.

Lifecycle:

1. **Input normalization** converts dataclasses, dictionaries, and simple objects from Planner, StoryboardEngine, DirectorEngine, CharacterEngine, and PromptEngine into plain scene dictionaries.
2. **Duration estimation** uses explicit scene or director timing when present, otherwise estimates timing from dialogue word count and natural pauses.
3. **Production instruction generation** creates camera, character placement, animation, dialogue, audio, render, asset, prompt-context, and statistics payloads.
4. **Validation** ensures every composed scene has camera data, referenced characters have placements, dialogue timing fits the render duration, and render settings are positive.
5. **Serialization** exports and imports `ScenePackage` JSON without invoking WorkflowEngine or rendering video.

The composer integrates with Planner, StoryboardEngine, DirectorEngine, CharacterEngine, PromptEngine, and VideoEngine by accepting their outputs or references as constructor dependencies. It intentionally does not call WorkflowEngine and does not render video; VideoEngine or RenderScheduler can consume the resulting package later.

## Audio Pipeline

MinikFistik Studio includes a provider-independent `studio.audio` package for producing all scene and episode audio without coupling to video rendering or workflow orchestration. The pipeline consumes `ScenePackage` instances produced by `SceneComposer`, including existing dialogue instructions, audio instructions, speaker order, emotion metadata, timing, ambience/music layer names, and estimated scene duration.

Core responsibilities:

- synthesize or reuse cached dialogue and narration clips;
- maintain stable speaker-to-voice assignments;
- build deterministic audio timelines with dialogue, pauses, ambience, music, and scene regions;
- normalize clips with Python-only WAV utilities when optional tools are not installed;
- mix dialogue-priority scene WAVs and complete episode WAVs;
- export atomic timeline and manifest JSON files under `runtime/audio/<episode_id>/`.

The public entry point is `AudioEngine`. It registers providers behind the `AudioProvider` interface, ships with an offline `MockAudioProvider`, and keeps Kokoro, XTTS, and Piper integrations lazily imported so `import studio.audio` remains dependency-light.

## Production Pipeline Stabilization Audit

The integration sprint keeps the dependency direction explicit: configuration and shared contracts feed domain engines; domain engines feed composition and scheduling; rendering and audio stay below the integration pipeline; UI code remains above the pipeline. Lower-level engines do not import Gradio or UI modules, VideoEngine and AudioEngine remain independent, SceneComposer only packages scene data, PromptEngine only builds prompts, QueueManager only persists render jobs, and MemoryEngine remains provider-independent.

```mermaid
flowchart TD
  Config[config and shared contracts] --> Domain[AIPlanner / MemoryEngine / StoryboardEngine / DirectorEngine]
  Domain --> Compose[SceneComposer / PromptEngine]
  Compose --> Schedule[QueueManager / RenderScheduler]
  Schedule --> Video[VideoEngine]
  Compose --> Audio[AudioEngine]
  Video --> Integration[StudioPipeline integration]
  Audio --> Integration
  Integration --> UI[UI]
```

Important corrections made in this audit:

- Added a lightweight `studio.integration` package instead of duplicating engine-owned models.
- Standardized pipeline identifiers around `episode_id`, deterministic `scene_id`, and one-based `scene_number`.
- Standardized integration durations to seconds and progress to `0.0..100.0` percentages.
- Added deterministic manifest serialization with atomic writes and configuration fingerprint checks.
- Kept optional video, TTS, and prompt-provider dependencies out of tests by supporting dry-run/mock mode.
- Added integration configuration fields without removing existing `StudioConfig` APIs.

Remaining technical debt: deeper static import-cycle checks, stricter mypy typing across legacy modules, and broader adapter coverage for future ProductionController work should be addressed before LipSync, MergeEngine, or ProductionController are implemented.

## Animation and LipSync Engine

The `studio.animation` package adds a backend-independent Animation Engine after the existing Video and Audio stages. It reuses `ScenePackage`, `SceneAudioPackage`, and `AudioTimeline` contracts, builds deterministic scene-level animation timelines, dispatches to a provider, writes manifests, and supports cache/resume behavior without requiring GPU-only packages at import time.

## Merge and Export Engine

The pipeline now supports an optional Merge stage after Animation. The stage uses `studio.export.MergeEngine` to assemble rendered videos, audio, animation-enhanced videos, subtitles, thumbnails, metadata, and chapter information into `runtime/output/<episode_id>/`. It is backend-independent: FFmpeg is used when available for video concatenation, while deterministic mock merging keeps tests and dry-run production resumable without GPU, network, or codec dependencies.

Pipeline order:

Planner → Storyboard → Director → SceneComposer → Prompt → Video → Audio → Animation → Merge

The Merge stage writes `episode.mp4`, `episode.wav`, `episode.srt`, `episode.vtt`, `thumbnail.png`, `metadata.json`, `chapters.json`, and `manifest.json`. Export profiles are defined in `studio/export/exporter.py` for YouTube, YouTube Shorts, TikTok, Instagram Reels, and Archive delivery.

## ProductionController orchestration

The production package adds a UI-neutral `ProductionController` above the existing `StudioPipeline`. Engines remain independent of the controller; the controller coordinates lifecycle state, manifests, progress, retry/resume/pause/cancel, final validation, and health checks without importing Gradio or replacing working engines.

## Studio UI v2

Studio UI v2 is now a Turkish, mobile-first video creation interface. The default page is **Video Oluştur**, with a beginner-friendly five-step wizard that hides production complexity until the user opens **Üretim Durumu**. The UI still preserves the Gradio deployment model through `studio.ui.create_app()` and `python -m studio.ui`.

The UI remains a thin adapter over `ProductionController`: validation, draft creation, dry runs, mock runs, production runs, manifests, health checks, and progress values all come from controller and engine contracts. Pipeline stages are rendered only on the production progress page, while raw JSON and technical diagnostics are restricted to **Geliştirici**.

Mobile Safari support is built around a bottom navigation bar, safe-area-aware sticky actions, 16px inputs, 44px touch targets, and no desktop inspector on small screens. The persistent signature `AI Production Engine • faruk07` remains visible without overlapping controls.

The production button now uses the real Wan 2.2 image-to-video ComfyUI API workflow in `studio.workflow.ComfyWorkflow` for production mode. Uploaded starting images are copied into managed runtime inputs, the workflow template at `workflows/wan22/wan22_i2v_api.json` is validated and deep-copied, ComfyUI is checked through `/system_stats`, and completion is accepted only after a real MP4 exists in `runtime/outputs/`. Dry-run and mock modes continue to use the existing `ProductionController` path without contacting ComfyUI.
