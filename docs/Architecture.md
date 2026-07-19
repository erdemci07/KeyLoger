# MinikFistik Studio Architecture

## SceneComposer lifecycle

`SceneComposer` is the production-data assembly boundary between planning systems and rendering systems. It accepts a storyboard scene, a director plan, and character data, then returns a validated `ScenePackage` that is ready for a renderer or scheduler to consume.

Lifecycle:

1. **Input normalization** converts dataclasses, dictionaries, and simple objects from Planner, StoryboardEngine, DirectorEngine, CharacterEngine, and PromptEngine into plain scene dictionaries.
2. **Duration estimation** uses explicit scene or director timing when present, otherwise estimates timing from dialogue word count and natural pauses.
3. **Production instruction generation** creates camera, character placement, animation, dialogue, audio, render, asset, prompt-context, and statistics payloads.
4. **Validation** ensures every composed scene has camera data, referenced characters have placements, dialogue timing fits the render duration, and render settings are positive.
5. **Serialization** exports and imports `ScenePackage` JSON without invoking WorkflowEngine or rendering video.

The composer integrates with Planner, StoryboardEngine, DirectorEngine, CharacterEngine, PromptEngine, and VideoEngine by accepting their outputs or references as constructor dependencies. It intentionally does not call WorkflowEngine and does not render video; VideoEngine or RenderScheduler can consume the resulting package later.

## Character Engine

`studio/character_engine.py` provides a file-backed `CharacterEngine` for loading unlimited production characters without hardcoded character logic. Each character is represented by dataclasses for `CharacterProfile`, `CharacterVoice`, `CharacterMetadata`, `CharacterAssets`, and the aggregate `Character` model.

### Folder structure

Characters live under `assets/characters/`. Every character owns a folder containing its profile, prompts, voice configuration, metadata, and image references:

```text
assets/characters/
  CharacterFolder/
    profile.json
    reference.png
    face.png
    body.png
    prompt_positive.txt
    prompt_negative.txt
    voice.json
    metadata.json
```

Only the folder contents define a character. Adding future characters requires adding another complete folder; no Python changes are required.

### Loading

`CharacterEngine()` defaults to the repository `assets/characters` directory and also accepts a custom directory for tests or deployments. It exposes APIs to load one character, load all characters, list available character folders, check existence, access images, and retrieve voice settings.

### Cache and reload

Loaded characters are cached by folder name. The cache stores a fingerprint of required and optional character files using modification time and size. A cached character is reused while files are unchanged, and the engine transparently reloads a character when any watched file changes. `reload()` refreshes all available characters and removes cache entries for deleted character folders.

### Validation

Validation runs before loading and raises informative exceptions when a character folder is missing or incomplete. Required files are `profile.json`, `voice.json`, `metadata.json`, `reference.png`, `prompt_positive.txt`, and `prompt_negative.txt`. JSON files are parsed during validation so malformed definitions fail before runtime use.

### Integration points

Planner, StoryboardEngine, PromptEngine, and VideoEngine should consume `CharacterEngine` instead of embedding character-specific logic. Planner and StoryboardEngine can select character IDs/folders, PromptEngine can call `build_positive_prompt()` and `build_negative_prompt()`, and VideoEngine can use reference, face, body, and voice accessors for generation inputs.
