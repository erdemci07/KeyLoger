# Animation and LipSync Engine

The Animation Engine enhances already-rendered scene videos after the Video and Audio stages. It consumes existing `ScenePackage`, `SceneAudioPackage`/`AudioTimeline`, scene identifiers, character placements, dialogue timing, and director metadata; it does not create prompts, storyboards, dialogue, audio mixes, or final episode merges.

```mermaid
flowchart TD
  Planner --> Storyboard --> Director --> SceneComposer --> Prompt --> Video --> Audio --> Animation
  Animation --> Timeline[AnimationTimeline]
  Timeline --> Provider[AnimationProvider]
  Provider --> Manifest[AnimationManifest]
```

## Provider interface

Providers implement `provider_name`, `capabilities`, `health_check`, `prepare`, `animate`, and `supports_request`. The mock backend requires no GPU, network, FFmpeg, or optional packages. Wav2Lip, MuseTalk, LivePortrait, and FaceFusion wrappers are lazy and raise provider-specific dependency errors until configured.

## Timeline and lip-sync mapping

`AnimationTimeline` stores canonical seconds and deterministic event IDs. Dialogue speakers are mapped explicitly to stable character IDs before lip-sync events are generated, preventing silent assignment to the wrong character. Multi-speaker and overlapping dialogue are represented as separate `lip_sync` events.

## Secondary animation and conflicts

The engine adds deterministic blinks, breathing, speech nods, expression events from dialogue emotion, director gestures, and gaze events. Priority rules suppress incompatible lower-priority events: lip-sync overrides generic mouth events, gestures override idle motion, and strong expressions can suppress blinks.

## Strictness, cache, resume

Strict lip-sync raises on mandatory provider failure. Non-strict mode records a structured failure and keeps the scene resumable. Cache keys include provider name, media identities, timeline fingerprint, and settings. Scene folders contain `timeline.json`, `animation_manifest.json`, and `animated_scene.mp4`; existing completed manifests are reused during resume.

## Adding a provider

Subclass `AnimationProvider`, return accurate capabilities, validate paths, use argument-list subprocess calls (never `shell=True`), capture diagnostics, and avoid importing optional packages at module import time.
