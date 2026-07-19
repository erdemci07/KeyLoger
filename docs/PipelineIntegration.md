# Pipeline Integration

`studio.integration` is a stabilization layer, not the final ProductionController. It proves that existing engines can exchange data from planning through scene audio generation without introducing a giant universal model.

## Stages

1. `planning`
2. `storyboarding`
3. `directing`
4. `composing`
5. `prompting`
6. `queued`
7. `rendering_video`
8. `generating_audio`
9. `completed`, `partial`, `failed`, or `cancelled`

## Shared Contract Rules

- `episode_id`: stable caller-provided identifier.
- `scene_number`: one-based integer numbering.
- `scene_id`: deterministic `<episode_id>:scene:<NNN>` string.
- Time fields use seconds: `duration_seconds`, `start_time_seconds`, and `end_time_seconds`.
- Progress fields use percentages from `0.0` to `100.0`.
- Paths are serialized as strings.
- Enums serialize to stable string values.
- Public result errors do not expose tracebacks; tracebacks are logged internally.

## Adapters

Adapters in `studio/integration/adapters.py` perform explicit field mapping. They validate required identifiers and positive durations, preserve source metadata where practical, and avoid mutating source objects.

## Resume Manifest

Manifests are written to `runtime/pipeline/<episode_id>/manifest.json` by default, or under `EpisodeRequest.output_directory`. The manifest includes the pipeline version, creation/update timestamps, status, completed stages/scenes, failed scenes, scene results, output paths, warnings, errors, and a configuration fingerprint.

Writes are atomic and deterministic JSON. Loading detects corrupt JSON, episode mismatches, version mismatches, configuration mismatches, and invalid status values.

## Mock Mode

Mock mode writes small placeholder video files and uses `MockAudioProvider` through `AudioEngine`. It does not require network access, GPU rendering, FFmpeg, Kokoro, XTTS, Piper, or ComfyUI.

## Smoke Test

Run:

```bash
python scripts/smoke_test_pipeline.py
```

The script builds a two-scene educational episode in a temporary directory and exits non-zero if the pipeline does not complete.

## Optional Animation Stage

The stabilized pipeline can enable animation after audio generation. The order is Planner → Storyboard → Director → SceneComposer → Prompt → Video → Audio → Animation. When enabled, scene results keep the animated scene path as the video output and include the `SceneAnimationPackage` in scene metadata. The final MergeEngine/ProductionController stage is intentionally not implemented in this sprint.

## ProductionController integration

`ProductionController` wraps the stabilized `StudioPipeline` for full episode lifecycle orchestration. The pipeline continues to own engine contract compatibility, while the controller owns production manifests, stage history, production modes, event callbacks, resume/retry/pause/cancel behavior, and final output validation.
