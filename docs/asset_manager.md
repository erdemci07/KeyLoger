# AssetManager

`AssetManager` creates production-safe export folders for MinikFistik Studio episodes and resolves all standard asset paths from one active episode root.

## Episode layout

```text
exports/
  Episode_0001/
    storyboard.json
    script.json
    metadata.json
    scenes/
      scene01.png
      scene01.mp4
      scene01.wav
    merged/
      episode.mp4
    thumbs/
      thumbnail.png
    logs/
      render.log
```

A `temp/` directory is also created for disposable intermediate files. `cleanup_temp()` removes `temp/` and `*.tmp` files inside the episode.

## Usage

```python
from minikfistik_studio import AssetManager

assets = AssetManager(
    "exports",
    resolution="1920x1080",
    fps=24,
    scene_count=8,
    duration=64.0,
    workflow_version="1.0.0",
    generator_version="1.0.0",
)
episode_dir = assets.create_episode()

scene_video = assets.get_scene_path(1, "mp4")
final_video = assets.get_final_video_path()
thumbnail = assets.get_thumbnail_path()
```

## Metadata

`create_episode()` writes `metadata.json` automatically with:

- `episode_id`
- `created_at`
- `resolution`
- `fps`
- `scene_count`
- `duration`
- `workflow_version`
- `generator_version`
- `status`

## Resume support

Use `get_next_scene_number("mp4")` to continue after the last completed scene video. If `scene01.mp4`, `scene02.mp4`, and `scene03.mp4` already exist, the method returns `4`, allowing generation to restart at `scene04.mp4`.

## Safety guarantees

- Episodes are allocated as the next available `Episode_xxxx` folder.
- Existing episode folders are never overwritten.
- Concurrent `create_episode()` calls are protected by a process-local lock plus atomic directory creation.
- Scene extensions are normalized and validated to prevent unsafe filenames.
