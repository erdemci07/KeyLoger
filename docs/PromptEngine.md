# Prompt Engine Architecture

## Prompt lifecycle

`PromptEngine` is the single source of truth for prompt generation in
MinikFistik Studio. Callers provide a `PromptContext` and receive a validated
`PromptPackage` from `PromptEngine.build()` containing section-level prompts and
combined positive and negative prompts.

## Prompt composition

Positive prompts are composed deterministically in this order:

1. Character prompts
2. Environment
3. Educational action
4. Emotion
5. Animation description
6. Camera
7. Lighting
8. Style
9. Consistency additions

The engine exposes section builders so Planner, StoryboardEngine, VideoEngine,
WorkflowEngine, and other modules can consume either complete packages or the
individual prompt sections without manually concatenating prompt strings.

## Prompt fragment system

Reusable prompt fragments are stored under `assets/prompts/` in category
folders: `positive`, `negative`, `camera`, `motion`, `lighting`, `environment`,
`styles`, and `consistency`. Fragments are loaded dynamically, cached by file
metadata, and automatically reloaded when their source files change.

## Style system

The active visual style is selected through `PromptContext.style`, allowing
style switching without changing caller code. Supported style fragments include
2D cartoon, 3D animation, Pixar inspired, storybook, watercolor, paper cut,
anime, and stop motion.
