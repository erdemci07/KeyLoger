# Studio UI v2

Studio UI v2 is the final desktop-browser interface for operating MinikFistik Studio. It upgrades the Gradio application rather than replacing deployment patterns: `studio.ui.create_app()` returns a launchable Gradio Blocks app and `python -m studio.ui` launches it directly.

## Layout

- **Top navigation**: studio name, project/episode context, production mode, GPU/VRAM, CPU/RAM, theme, settings, and notifications.
- **Left sidebar**: Dashboard, Episodes, Production, Characters, Assets, Memory, Queue, Exports, Logs, Settings, Health, and Developer entries with icons and keyboard-focus styles.
- **Center workspace**: dashboard statistics, quick production overview, episode creation, and pipeline cards.
- **Right inspector**: selected episode/job/scene/memory/export details rendered from UI state and progress models.
- **Bottom status bar**: mode, provider, GPU, FPS, queue size, version, and `AI Production Engine • faruk07`.

## Components

- `StudioUIV2` owns UI-only state, Gradio wiring, event capture, and render-model helpers.
- `StudioUIState` stores selected page, selected episode/item, and theme.
- `render_shell()` creates the responsive shell used across Studio pages.
- `studio_css()` defines rounded cards, subtle shadows, light/dark theme behavior, responsive breakpoints, focus states, and the brand signature.

## Episode creation flow

The Episode Creator collects title, topic, age range, duration, target language, characters, environment, learning goals, style preset, voice preset, animation preset, export profile, and collapsible advanced JSON settings. Buttons map directly to controller operations:

- **Validate** → `ProductionController.validate_request()`
- **Save Draft** → `ProductionController.create_episode()`
- **Dry Run** → `ProductionController.produce_episode()` with `ProductionMode.DRY_RUN`
- **Mock Run** → `ProductionController.produce_episode()` with `ProductionMode.MOCK`
- **Produce Episode** → `ProductionController.produce_episode()` with `ProductionMode.PRODUCTION`

## State flow and ProductionController integration

Studio UI v2 translates browser form values into `EpisodeRequest` metadata and `ProductionOptions`. From that point onward, production work remains in `ProductionController` and existing engines. The UI reads controller manifests for episode status, stage history, scene states, export outputs, warnings, failures, and health checks. It reads `ProgressEngine` snapshots for live progress fields such as overall progress, scene progress, ETA, current stage, current scene, completed scenes, failed scenes, queued scenes, and running workers.

## Accessibility and responsiveness

Navigation buttons include ARIA labels, keyboard focus outlines, high-contrast-friendly borders, reasonable system font scaling, and responsive layout rules. Wide screens use sidebar/workspace/inspector columns; tablet layouts collapse the inspector; small layouts keep the signature visible in the status area without overlapping controls.

## Future improvements

- Add real virtual scrolling when render-job and log counts exceed the initial lightweight UI lists.
- Add richer notification persistence after the backend exposes a notification store.
- Add provider-specific GPU/VRAM telemetry when deployment environments standardize device metrics.
