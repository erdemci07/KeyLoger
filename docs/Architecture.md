# MinikFistik Studio Architecture

## Prompt lifecycle

`PromptEngine` is the single source of truth for prompts. A caller creates a
`PromptContext`, passes it to `PromptEngine.build()`, and receives a validated
`PromptPackage` containing individual sections and combined positive/negative
prompts.

## Prompt composition

Positive prompts are composed in a fixed order: character prompts, environment,
educational action, emotion, animation, camera, lighting, style, and consistency.
Negative prompts are assembled from the shared negative fragment set.

## Prompt fragment system

Reusable text fragments live in `assets/prompts/` by category: `positive`,
`negative`, `camera`, `motion`, `lighting`, `environment`, `styles`, and
`consistency`. The engine loads fragments dynamically, caches them by file
modification time, and reloads changed files automatically.

## Style system

The active style is selected through `PromptContext.style`. Supported fragments
include 2D cartoon, 3D animation, Pixar inspired, storybook, watercolor, paper
cut, anime, and stop motion. Switching styles changes only the style section and
keeps the rest of the prompt lifecycle stable.
