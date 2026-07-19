# Director Engine

The Director Engine converts a storyboard into a deterministic cinematic production plan for MinikFistik Studio. It does not call an LLM; it uses local style presets and storyboard metadata.

## Responsibilities

- Camera pacing and framing variety
- Speaking order selection from explicit `speaking_order`, dialogue speakers, or scene characters
- Emotional pacing across the story arc
- Animation pacing and key action extraction
- Scene transitions
- Shot duration estimation
- Anti-monotony notes for adjacent scenes
- Educational rhythm notes for each scene

## Styles

Supported directing styles are:

- `educational`
- `calm`
- `funny`
- `adventure`
- `storybook`
- `pixar inspired`

Style names are case-insensitive and accept hyphens or underscores in place of spaces.

## Example

```python
from studio.director_engine import DirectorEngine

storyboard = {
    "scenes": [
        {
            "id": "intro",
            "title": "Meet Fractions",
            "characters": ["Narrator", "Mina"],
            "learning_goal": "fractions are equal parts",
            "actions": ["show a sliced apple"],
        }
    ]
}

engine = DirectorEngine(style="educational")
plan = engine.direct_storyboard(storyboard)
json_payload = engine.export_json(plan)
```

## Validation

`validate()` ensures that plans contain scenes, every scene has a positive duration and speaking order, and adjacent scenes do not repeat both framing and movement.
