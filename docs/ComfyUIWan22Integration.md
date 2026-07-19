# ComfyUI Wan 2.2 Image-to-Video Integration

MinikFıstık Studio uses a real ComfyUI HTTP API workflow for Wan 2.2 image-to-video production. The integration lives in `studio.workflow.ComfyWorkflow` and is called by the Turkish Studio UI when the user presses **Videoyu Oluştur** in production mode.

## Workflow file location

The API workflow is stored at:

```text
workflows/wan22/wan22_i2v_api.json
```

The workflow is loaded from disk and deep-copied for every render request so user runs cannot mutate the shared template.

## Required Wan models

The ComfyUI instance must already have the Wan 2.2 image-to-video nodes, video save node, and the high-noise / low-noise model assets required by the workflow. For **Hızlı Test**, the 4-step LoRA path must be available. For **Kaliteli Video**, the normal 20-step workflow path must be available.

## ComfyUI URL

`COMFYUI_URL` defaults to:

```text
http://127.0.0.1:8188
```

The client first verifies ComfyUI with `GET /system_stats` before submitting a prompt.

## Node mapping

| Purpose | Node | Input |
| --- | --- | --- |
| LoadImage | `97` | `image` |
| SaveVideo | `108` | `filename_prefix` |
| WanImageToVideo | `129:98` | `width`, `height`, `length`, `start_image` |
| Positive prompt | `129:93` | `text` |
| Negative prompt | `129:89` | `text` |
| Seed | `129:86` | `noise_seed` |
| Duration | `129:161` | `value` |
| FPS | `129:162` | `value` |
| Duration-to-frame expression | `129:163` | expression node |
| Enable 4-step LoRA | `129:131` | `value` |
| Normal steps | `129:128` | `steps` or `value` |
| Fast steps | `129:118` | `steps` or `value` |

If any required node or input is missing, Studio raises a Turkish workflow validation error instead of submitting an invalid graph.

## API submission flow

1. `GET /system_stats` verifies ComfyUI availability.
2. Load and deep-copy `workflows/wan22/wan22_i2v_api.json`.
3. Validate required node IDs and inputs.
4. Copy the Gradio upload into `runtime/inputs/`.
5. `POST /upload/image` uploads the managed image to ComfyUI.
6. Replace LoadImage node `97.inputs.image` with the ComfyUI upload filename.
7. Replace positive prompt, negative prompt, duration, FPS, seed, resolution, LoRA preset, and output prefix.
8. `POST /prompt` submits the workflow.
9. Parse `prompt_id` from the response.
10. Poll `GET /queue` and `GET /history/{prompt_id}` with bounded intervals and maximum timeout.
11. Locate SaveVideo output from node `108`.
12. Download with `GET /view` or copy from a local resolved path.
13. Write the final MP4 into `runtime/outputs/`.
14. Return `WorkflowResult.output_path` only after the real file exists and is non-empty.

## Runtime directories

Studio creates and preserves:

- `runtime/inputs/` — managed copies of uploaded starting images.
- `runtime/outputs/` — generated Wan 2.2 videos copied from ComfyUI.
- `runtime/manifests/` — UI/runtime integration manifests.

Existing production files are never deleted by the workflow client or deployment scripts.

## Production presets

### Hızlı Test

- Enables node `129:131`.
- Sets 4-step mode.
- Defaults to 5 seconds.
- Defaults to 16 FPS.
- Defaults to 640×640.
- Intended for quick validation renders.

### Kaliteli Video

- Disables node `129:131`.
- Uses the normal 20-step workflow path.
- Defaults to 16 FPS.
- Intended for final higher-quality generation.

Node IDs and technical options are hidden from beginner users and visible only in developer documentation or the **Geliştirici** page.

## Beginner video creation flow

The Turkish UI asks for video title, topic, starting image, characters, environment, visual style, movement description, duration, format, and quality preset. The UI assembles a simple positive prompt from topic, characters, environment, movement, and selected visual style. A child-safe negative prompt is used by default, with optional override inside **Gelişmiş Ayarlar**.

## Local launch

```bash
COMFYUI_URL=http://127.0.0.1:8188 python -m studio.ui
```

`STUDIO_HOST` defaults to `0.0.0.0` and `STUDIO_PORT` defaults to `7860`.

## Vast.ai update and restart

Use:

```bash
scripts/update_and_restart_studio.sh
```

The script rejects tracked local changes, checks out `main`, pulls with `--ff-only`, installs with `python -m pip install -e .`, and invokes `scripts/restart_studio.sh`.

## Logs

Studio UI logs are written to:

```text
runtime/studio-ui.log
```

The Studio process PID is written to:

```text
runtime/studio-ui.pid
```

## Troubleshooting

- **ComfyUI bağlantısı kurulamadı**: verify ComfyUI is running at `COMFYUI_URL` and `GET /system_stats` responds.
- **Workflow düğümü eksik**: export the Wan 2.2 workflow again and confirm the documented node IDs exist.
- **Oluşan video dosyası bulunamadı**: check ComfyUI history for SaveVideo node `108` and verify the video node writes MP4 output.
- **Video üretimi zaman aşımına uğradı**: increase render timeout or test with **Hızlı Test** first.
