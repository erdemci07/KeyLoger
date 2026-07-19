# Export Engine

The production-grade Merge and Export Engine lives in `studio/export`. It runs after the Animation Engine and assembles completed scene artifacts into deliverable episode assets under `runtime/output/<episode_id>/`.

## Merge Flow

1. `MergeEngine.collect_scene_outputs()` sorts pipeline, audio, animation, or scene package results by `scene_number`.
2. `validate_episode()` checks deterministic ordering, missing scenes, missing video or animation outputs, missing audio, and duration metadata warnings.
3. `merge_video()` creates `episode.mp4`. When FFmpeg is available and source files exist, it uses concat demuxing. Without FFmpeg it writes a deterministic mock merge for tests and dry-run environments.
4. `merge_audio()` creates `episode.wav` with deterministic fallback behavior. The API exposes normalization, fade, crossfade, silence, and continuity options for backend-specific implementations.
5. `merge_subtitles()` writes SRT, VTT, and JSON subtitle timelines with speakers, timecodes, and language placeholders.
6. `generate_thumbnail()`, `generate_metadata()`, and `generate_chapters()` create the remaining deliverables.
7. `manifest.json` records completed steps, artifact paths, duration, profile, status, and the cache fingerprint.

## Export Profiles

Built-in profiles are:

- YouTube: 1920x1080, 24 fps, H.264
- YouTube Shorts: 1080x1920, 30 fps, H.264
- TikTok: 1080x1920, 30 fps, H.264
- Instagram Reels: 1080x1920, 30 fps, H.264
- Archive: 1920x1080, 24 fps, H.264 with all metadata deliverables

Each profile controls target resolution, FPS, codec, thumbnail generation, metadata generation, and subtitle inclusion.

## Resume and Cache

Exports are resumable. `resume_export()` loads `manifest.json`, skips completed steps with the same deterministic fingerprint, and continues missing video, audio, subtitle, thumbnail, metadata, or chapter work. `ExportCache` stores profile fingerprints in `runtime/export_cache` to prevent rebuilding identical exports.

## Metadata

`metadata.json` includes episode id, title, description, duration, scene count, characters, topics, vocabulary, provider information, pipeline version, and timestamps.

## Subtitles

The subtitle engine writes:

- `episode.srt`
- `episode.vtt`
- `subtitles.json`

Cues include speaker names, start and end timecodes, text, and language placeholders.
