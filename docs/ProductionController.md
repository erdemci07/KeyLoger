# ProductionController

`ProductionController` is the UI-neutral orchestration layer above `StudioPipeline` and the production engines. It coordinates request validation, memory context, planning, storyboard, direction, scene composition, prompt generation, queueing, video, audio, animation/lip-sync, merge/export, final validation, and memory finalization.

```mermaid
flowchart TD
  A[Episode Request] --> B[Memory Context]
  B --> C[Planning]
  C --> D[Storyboard]
  D --> E[Direction]
  E --> F[Scene Composition]
  F --> G[Prompt Generation]
  G --> H[Queue / Scheduling]
  H --> I[Video Rendering]
  I --> J[Audio Generation]
  J --> K[Animation / LipSync]
  K --> L[Merge / Export]
  L --> M[Final Episode Deliverables]
```

## State machine

The canonical stage history is persisted in `runtime/production/<episode_id>/manifest.json`. Invalid jumps raise structured `InvalidTransitionError` exceptions.

```mermaid
stateDiagram-v2
  created --> validating
  validating --> loading_memory
  loading_memory --> planning
  planning --> storyboarding
  storyboarding --> directing
  directing --> composing
  composing --> prompting
  prompting --> queueing
  queueing --> rendering_video
  rendering_video --> generating_audio
  generating_audio --> animating
  animating --> merging
  merging --> exporting
  exporting --> finalizing
  finalizing --> completed
  validating --> paused
  rendering_video --> paused
  paused --> rendering_video
  rendering_video --> cancelled
  rendering_video --> failed
```

## Modes

- `dry_run` validates inputs and creates deterministic plans/manifests without real providers.
- `mock` executes the full path with deterministic mock media files.
- `production` enforces production validation and never silently falls back to mock providers.

## Operations

The controller exposes episode creation, preparation, full production, scene production, resume, retry, pause/resume, cancellation, status, progress, manifest retrieval, health checks, and safe shutdown. Pause and cancellation are cooperative and persisted in the manifest. Retry history and original failures are retained.

## Manifest

The manifest includes schema and pipeline versions, request/options, mode, status, current/previous stages, full stage history, timestamps, scene states, completed stages, warnings, failures, retry history, provider selection, configuration fingerprint, memory status, export outputs, final validation, and controller version. Writes are deterministic and atomic, and loading performs corruption and schema checks.

## Events and health

Callbacks can subscribe to lifecycle events such as `episode_created`, `stage_started`, `progress_updated`, `pause_requested`, `cancelled`, and `episode_completed`. Callback exceptions are logged and isolated. `health_check()` returns structured component status without exposing secrets.

## StudioPipeline vs ProductionController

`StudioPipeline` remains the engine integration layer and is preserved for compatibility. `ProductionController` sits above it to add lifecycle state, manifests, retry/resume/pause/cancel semantics, progress policy, validation, and UI-facing orchestration.
