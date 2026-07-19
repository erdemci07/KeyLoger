# Studio UI v2

Studio UI v2 is a Turkish, mobile-first video creation interface for MinikFıstık Studio. It is designed for beginners who do not know AI models, ComfyUI workflows, prompts, seeds, or production settings. The interface keeps orchestration inside `ProductionController`; the UI only converts friendly form values into `EpisodeRequest` and `ProductionOptions`.

## Turkish beginner workflow

The default page is **Video Oluştur** and the first visible content is **Yeni Video Oluştur** with the guidance text “Konunu, karakterini ve başlangıç görselini seç. Gerisini MinikFıstık Studio hazırlasın.” The creation flow is a five-step wizard:

1. **Video Bilgileri** — video title, topic, target age, and friendly duration preset.
2. **Karakter ve Ortam** — characters, environment, and optional learning goal.
3. **Görsel ve Hareket** — starting image upload and movement description.
4. **Video Ayarları** — duration, video format, and quality preset.
5. **Kontrol ve Üretim** — validation, draft saving, dry run, simulation, or final production.

The beginner choices are Turkish labels mapped internally to production-safe values. For example, “Masal kitabı” maps to `storybook`, “YouTube yatay video” maps to `youtube`, and “Hızlı Test” maps to the Wan 2.2 4-step LoRA preset. The starting image is mandatory for the current Wan 2.2 image-to-video workflow.

## Mobile navigation

Below 768px the desktop sidebar is hidden and a compact bottom navigation bar is shown with five primary destinations:

- Video Oluştur
- Videolarım
- Üretim
- Dosyalar
- Ayarlar

The bottom navigation and sticky production action respect mobile Safari safe areas with `env(safe-area-inset-bottom)`. Inputs and buttons use at least 16px font size and 44px touch targets to avoid iPhone auto-zoom and improve touch comfort.

## Production progress page

Large pipeline stages are intentionally not shown above the video creation form. They appear on **Üretim Durumu**, which displays:

- overall production percentage
- current operation
- current scene
- estimated remaining time
- completed scenes
- failed scenes
- queued scenes
- production start time
- generated video file

The pipeline timeline uses Turkish stage names: Hafıza, Planlama, Hikâye, Yönetmenlik, Sahne Tasarımı, İçerik Hazırlama, Video, Ses, Animasyon, Birleştirme, and Dışa Aktarma. On mobile this appears as a compact vertical timeline.

## Advanced settings

**Gelişmiş Ayarlar** is collapsed by default and includes the warning “Bu alan normal video üretimi için gerekli değildir.” Existing advanced JSON remains supported internally, but raw JSON is not shown to beginner users by default. Technical JSON output belongs on the **Geliştirici** page.

## Launch locally

From the repository root:

```bash
python -m studio.ui
```

The app reads `STUDIO_HOST` and `STUDIO_PORT`; defaults are `0.0.0.0` and `7860`.

## Update and restart on Vast.ai

Two deployment scripts are provided:

```bash
scripts/restart_studio.sh
scripts/update_and_restart_studio.sh
```

`restart_studio.sh` activates `/workspace/.venv`, changes to `/workspace/MinikFistikStudio`, keeps ComfyUI running, stops only the previous MinikFıstık Studio process recorded in the Studio PID file, starts the UI with `nohup`, and verifies the configured port responds.

`update_and_restart_studio.sh` refuses to continue when tracked local changes exist, fetches origin, checks out `main`, pulls with `--ff-only`, installs the project with `python -m pip install -e .`, and then calls `scripts/restart_studio.sh`.

## Environment variables

- `COMFYUI_URL` — defaults to `http://127.0.0.1:8188`.
- `STUDIO_HOST` — defaults to `0.0.0.0`.
- `STUDIO_PORT` — defaults to `7860`.

## Runtime files

- Log file: `runtime/studio-ui.log`
- PID file: `runtime/studio-ui.pid`

Runtime production files are not deleted by either deployment script.

## Footer

The footer signature is displayed exactly as:

**AI Production Engine • faruk07**

## Wan 2.2 production integration

When **Videoyu Oluştur** is used in production mode, Studio validates and copies the uploaded PNG/JPG/JPEG/WEBP starting image into `runtime/inputs/`, assembles a simple child-friendly prompt, submits `workflows/wan22/wan22_i2v_api.json` through the ComfyUI HTTP API, and copies the real MP4 result into `runtime/outputs/`. A production run is only reported as ready when the generated video file exists. Full node mapping and troubleshooting are documented in `docs/ComfyUIWan22Integration.md`.
