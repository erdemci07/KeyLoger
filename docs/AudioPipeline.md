# Audio Pipeline

The Audio Pipeline is the production audio layer for MinikFistik Studio. It is more than a TTS wrapper: it organizes, caches, normalizes, places, mixes, and exports the audio assets needed by scenes and complete episodes.

## Architecture

`studio/audio/` contains focused modules:

- `audio_engine.py` orchestrates providers, cache lookup, SceneComposer integration, timeline export, scene mixing, and episode export.
- `models.py` defines audio-specific dataclasses such as `AudioRequest`, `AudioResult`, `AudioClip`, `SceneAudioPackage`, `EpisodeAudioPackage`, `MixSettings`, `NormalizationSettings`, and `ProviderCapabilities`.
- `timeline.py` provides deterministic `AudioTimeline`, `AudioTrack`, and `TimelineEvent` serialization, validation, and overlap detection.
- `cache.py` implements a thread-safe SHA-256 request cache with atomic metadata writes, hit/miss/corruption statistics, and cleanup.
- `normalizer.py` contains import-safe WAV normalization, silence trimming, clipping prevention, channel conversion, and DC-offset handling.
- `mixer.py` places clips on timelines, applies gains, ducks music/ambience under dialogue, prevents clipping, and writes scene/episode WAV files.
- `providers/` contains the abstract `AudioProvider`, offline mock provider, and lazy optional provider adapters.

## Provider Interface

Providers implement:

- `synthesize(request, output_path)`
- `health_check()`
- `provider_name()`
- `capabilities()`

Capabilities describe streaming, emotion, multi-speaker output, voice cloning, speed and pitch control, supported languages, and sample rates. The engine checks capabilities before synthesis. Unsupported requested features degrade gracefully and are recorded in `AudioResult.warnings` while preserving request metadata.

## SceneComposer Integration

`AudioEngine.generate_scene_audio(scene_package)` consumes the existing SceneComposer objects instead of redefining scene models. It reads `ScenePackage.dialogues`, `ScenePackage.audio`, character/speaker assignments, emotion, start/end timing, pause regions, music/ambience names, and estimated duration. The method does not render video and does not call `WorkflowEngine`.

## Cache Lifecycle

The `AudioCache` key includes provider, text, speaker, voice, emotion, language, speed, pitch, sample rate, reference-audio identity, and provider configuration. Cache metadata is written atomically as deterministic JSON. Corrupt metadata is detected, counted, and removed. Cache entries can be cleared individually or all at once, and optional size limits trigger oldest-first cleanup.

## Timeline Lifecycle

Scene generation creates `timeline.json` beside `scene.wav`. Timelines include sample rate, channel count, scene bounds, tracks, dialogue events, pause events, clip file paths, speaker metadata, music/ambience regions, and mix metadata. Events are ordered deterministically by time, track, kind, and ID. Validation rejects negative timestamps and events outside scene duration, and optional overlap checks are available.

## Mixing Behavior

The mixer creates a silent WAV bed matching the timeline duration, overlays clips by timestamp, applies dialogue/music/ambience gain settings, ducks music and ambience when dialogue is active, and optionally normalizes the result. Dialogue remains prioritized for intelligibility.

## Optional Dependencies

The mock provider works with only the Python standard library. Kokoro, XTTS, Piper, and FFmpeg are optional. Real providers use lazy imports and return clear dependency errors from health checks or synthesis calls without breaking unrelated providers.

## Output Structure

The default layout is:

```text
runtime/audio/<episode_id>/
  scenes/
    scene_001/
      dialogue/
      narration/
      scene.wav
      timeline.json
  episode.wav
  episode_timeline.json
  manifest.json
```

Filenames are sanitized and timelines/manifests are written atomically.

## Resume and Failure Handling

If a completed `scene.wav` and `timeline.json` already exist, `generate_scene_audio(..., resume=True)` returns the completed scene package instead of regenerating it. Dialogue generation failures are mandatory errors. Missing music or ambience assets produce warnings and continue with dialogue-only audio. Episode generation records per-scene errors and continues when possible.

## Adding a Provider

1. Subclass `AudioProvider`.
2. Implement `provider_name`, `capabilities`, `health_check`, and `synthesize`.
3. Use lazy imports for optional dependencies.
4. Return `AudioResult` with warnings for degraded features.
5. Register it with `AudioEngine.register_provider(provider)`.
