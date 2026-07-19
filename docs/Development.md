# Development Notes

## Adding an Engine Without Circular Imports

- Put stable DTOs in the engine that owns them.
- Add only minimal adapter functions in `studio.integration.adapters` when another engine needs a different shape.
- Use `typing.TYPE_CHECKING` for type-only imports if direct annotations would create cycles.
- Do not import UI or Gradio from domain engines.
- Keep optional provider imports lazy and behind provider selection boundaries.

## Local Validation

Recommended checks for integration work:

```bash
python -m compileall studio
pytest
python scripts/smoke_test_pipeline.py
ruff check studio tests
black --check studio tests
mypy studio
```

Ruff, Black, and mypy should remain incremental; avoid enabling strict settings that create broad unrelated legacy failures unless those failures are fixed in the same sprint.

## Pipeline Extension Checklist

- Preserve `episode_id`, `scene_id`, and `scene_number`.
- Use seconds for durations and timestamps inside media timelines.
- Use `0.0..100.0` for progress.
- Return structured warnings and errors.
- Serialize paths as strings.
- Add mocked tests before wiring real providers.

## Production controller development

Use `ProductionOptions(mode=ProductionMode.DRY_RUN)` for validation-only development and `ProductionMode.MOCK` for no-GPU smoke tests. Run `scripts/smoke_test_production.py` before UI integration work. Do not add UI imports to `studio.production` and do not make engines depend on `ProductionController`.
