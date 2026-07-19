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
