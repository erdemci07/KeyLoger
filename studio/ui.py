"""Turkish, mobile-first Gradio Studio UI v2 for MinikFistik Studio.

The UI is intentionally a thin adapter. It translates beginner-friendly Turkish
form values into existing production contracts, then delegates orchestration to
ProductionController and existing engines.
"""

from __future__ import annotations

from dataclasses import dataclass
import html
import json
import os
from pathlib import Path
import shutil
import threading
from typing import Any
import uuid

from studio.integration.contracts import EpisodeRequest
from studio.production import ProductionController, ProductionMode, ProductionOptions
from studio.progress import ProgressEngine, format_eta
from studio.workflow import (
    ComfyWorkflow,
    DEFAULT_NEGATIVE_PROMPT,
    WorkflowError,
    WorkflowRequest,
)

CHECKING = "Kontrol ediliyor"
DEFAULT_PAGE = "Video Oluştur"
FOOTER_SIGNATURE = "AI Production Engine • faruk07"

PAGE_ITEMS = (
    ("🎬", "Video Oluştur"),
    ("📁", "Videolarım"),
    ("⏳", "Üretim Durumu"),
    ("🧸", "Karakterler"),
    ("🗂️", "Dosyalar"),
    ("🧠", "Hafıza"),
    ("🧾", "Üretim Sırası"),
    ("✅", "Hazır Videolar"),
    ("📜", "İşlem Kayıtları"),
    ("⚙️", "Ayarlar"),
    ("💚", "Sistem Durumu"),
    ("🛠️", "Geliştirici"),
)
MOBILE_NAV_ITEMS = (
    ("🎬", "Video Oluştur"),
    ("📁", "Videolarım"),
    ("⏳", "Üretim"),
    ("🗂️", "Dosyalar"),
    ("⚙️", "Ayarlar"),
)
WIZARD_STEPS = (
    "Video Bilgileri",
    "Karakter ve Ortam",
    "Görsel ve Hareket",
    "Video Ayarları",
    "Kontrol ve Üretim",
)
PIPELINE_STAGES = (
    ("loading_memory", "Hafıza"),
    ("planning", "Planlama"),
    ("storyboarding", "Hikâye"),
    ("directing", "Yönetmenlik"),
    ("composing", "Sahne Tasarımı"),
    ("prompting", "İçerik Hazırlama"),
    ("rendering_video", "Video"),
    ("generating_audio", "Ses"),
    ("animating", "Animasyon"),
    ("merging", "Birleştirme"),
    ("exporting", "Dışa Aktarma"),
)
STATUS_TR = {
    None: "Bekliyor",
    "waiting": "Bekliyor",
    "created": "Bekliyor",
    "pending": "Bekliyor",
    "queued": "Sırada",
    "running": "Hazırlanıyor",
    "completed": "Tamamlandı",
    "failed": "Başarısız",
    "cancelled": "İptal edildi",
    "paused": "Duraklatıldı",
}
STAGE_TR = {key: label for key, label in PIPELINE_STAGES}
STAGE_TR.update(
    {
        "validating": "Kontrol",
        "queueing": "Sıraya Alma",
        "finalizing": "Tamamlama",
        "completed": "Tamamlandı",
        "failed": "Başarısız",
        "cancelled": "İptal edildi",
        "paused": "Duraklatıldı",
    }
)
AGE_OPTIONS = ("2–4 yaş", "4–6 yaş", "6–8 yaş", "8–10 yaş")
DURATION_OPTIONS = {
    "Kısa test — yaklaşık 5 saniye": 0.1,
    "Kısa video — yaklaşık 30 saniye": 0.5,
    "Normal video — yaklaşık 1 dakika": 1.0,
    "Bölüm — yaklaşık 3 dakika": 3.0,
    "Uzun bölüm — yaklaşık 5 dakika": 5.0,
}
STYLE_OPTIONS = {
    "Masal kitabı": "storybook",
    "3D animasyon": "3d_animation",
    "2D çizgi film": "2d_cartoon",
    "Suluboya": "watercolor",
}
VOICE_OPTIONS = {
    "Sıcak anlatıcı": "warm_narrator",
    "Çocuk dostu": "child_friendly",
    "Neşeli ve enerjik": "energetic",
}
ANIMATION_OPTIONS = {
    "Yumuşak hareketler": "gentle",
    "Canlı ve ifadeli": "expressive",
    "Az hareketli": "minimal",
}
EXPORT_OPTIONS = {
    "YouTube yatay video": "youtube",
    "Dikey kısa video": "youtube_shorts",
    "Yüksek kaliteli arşiv": "archive",
}
ENVIRONMENT_OPTIONS = (
    "Renkli bahçe",
    "Sınıf",
    "Oyun parkı",
    "Orman",
    "Ev",
    "Özel ortam",
)


@dataclass(frozen=True)
class StudioUIState:
    """Serializable UI selection state shared by page callbacks."""

    page: str = DEFAULT_PAGE
    selected_episode: str | None = None
    selected_item_type: str = "video"
    selected_item_id: str | None = None
    theme: str = "system"
    current_step: int = 1
    is_submitting: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "selected_episode": self.selected_episode,
            "selected_item_type": self.selected_item_type,
            "selected_item_id": self.selected_item_id,
            "theme": self.theme,
            "current_step": self.current_step,
            "is_submitting": self.is_submitting,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "StudioUIState":
        if not data:
            return cls()
        return cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})


class StudioUIV2:
    """Mobile-first Turkish UI adapter for :class:`ProductionController`."""

    def __init__(
        self,
        controller: ProductionController | None = None,
        progress_engine: ProgressEngine | None = None,
        workflow: ComfyWorkflow | None = None,
    ) -> None:
        self.controller = controller or ProductionController()
        self.progress_engine = progress_engine or ProgressEngine()
        self.current_options = ProductionOptions(mode=ProductionMode.DRY_RUN)
        self.workflow = workflow
        self.runtime_directory = Path(
            getattr(self.controller, "runtime_directory", "runtime")
        )
        self.inputs_directory = self.runtime_directory / "inputs"
        self.outputs_directory = self.runtime_directory / "outputs"
        self.manifests_directory = self.runtime_directory / "manifests"
        for directory in (
            self.inputs_directory,
            self.outputs_directory,
            self.manifests_directory,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self._events: list[dict[str, Any]] = []
        self._event_lock = threading.RLock()
        self.controller.register_callback(self._record_event)

    def _record_event(self, event: Any) -> None:
        with self._event_lock:
            payload = event.to_dict() if hasattr(event, "to_dict") else dict(event)
            self._events.append(payload)
            self._events[:] = self._events[-500:]

    def build_episode_request(
        self,
        title: str,
        topic: str,
        image_file: Any,
        characters: str,
        environment: str,
        style_preset: str,
        movement_description: str,
        duration_label: str | int | float,
        export_profile: str,
        quality_preset: str = "Hızlı Test",
        advanced_settings: str = "{}",
    ) -> EpisodeRequest:
        title = title.strip()
        topic = topic.strip()
        character_list = _split_lines(characters)
        if not title:
            raise ValueError("Video başlığı boş bırakılamaz.")
        if not topic:
            raise ValueError("Lütfen video konusunu yazın.")
        if not character_list:
            raise ValueError("En az bir karakter seçin.")
        managed_image = self.prepare_input_image(image_file)
        advanced = _json_object(advanced_settings)
        duration_seconds = _duration_seconds(duration_label, quality_preset)
        fps = int(advanced.get("fps", 16))
        width = int(advanced.get("width", 640))
        height = int(advanced.get("height", 640))
        seed = int(advanced.get("seed", 1))
        style_value = _choice_value(STYLE_OPTIONS, style_preset)
        positive_prompt = build_positive_prompt(
            topic, character_list, environment, movement_description, style_preset
        )
        negative_prompt = str(
            advanced.get("negative_prompt") or DEFAULT_NEGATIVE_PROMPT
        )
        prefix = safe_filename_prefix(title)
        metadata = {
            "input_image_path": str(managed_image),
            "positive_prompt": positive_prompt,
            "negative_prompt": negative_prompt,
            "duration_seconds": duration_seconds,
            "fps": fps,
            "width": width,
            "height": height,
            "seed": seed,
            "filename_prefix": prefix,
            "quality_preset": quality_preset,
            "duration_label": str(duration_label),
            "characters": character_list,
            "environment": environment.strip() or "Renkli bahçe",
            "movement_description": movement_description.strip(),
            "style_preset": style_value,
            "export_profile": _choice_value(EXPORT_OPTIONS, export_profile),
            "advanced_settings": advanced,
        }
        scene_count = 1
        return EpisodeRequest(
            episode_id="",
            title=title,
            topic=topic,
            target_age="4–6",
            language="tr",
            scene_count=scene_count,
            metadata=metadata,
        )

    def validate_episode(self, *args: Any) -> str:
        try:
            request = self.build_episode_request(*args)
            self.controller.validate_request(
                request, ProductionOptions(mode=ProductionMode.DRY_RUN)
            )
            return friendly_dialog(
                "Kontrol tamam", "Video bilgileri üretim için hazır.", "success"
            )
        except Exception as exc:
            return friendly_error("Video kontrol edilemedi", exc)

    def save_draft(self, *args: Any) -> tuple[str, str]:
        try:
            request = self.build_episode_request(*args)
            episode_id = self.controller.create_episode(
                request, ProductionOptions(mode=ProductionMode.DRY_RUN)
            )
            return episode_id, friendly_dialog(
                "Taslak kaydedildi", f"Video taslağın hazır: {episode_id}", "success"
            )
        except Exception as exc:
            return "", friendly_error("Taslak kaydedilemedi", exc)

    def run_episode(self, mode: str, *args: Any) -> tuple[str, str]:
        try:
            self.current_options = ProductionOptions(
                mode=ProductionMode(mode), animation_enabled=True
            )
            request = self.build_episode_request(*args)
            if self.current_options.mode == ProductionMode.PRODUCTION:
                return self.run_wan22_production(request)
            result = self.controller.produce_episode(request, self.current_options)
            return result.episode_id, render_production_result(result.to_dict())
        except Exception as exc:
            return "", friendly_error("Video üretimi başlatılamadı", exc)

    def run_wan22_production(self, request: EpisodeRequest) -> tuple[str, str]:
        episode_id = self.controller.create_episode(request, self.current_options)
        metadata = dict(request.metadata)
        metadata["filename_prefix"] = (
            f"{metadata.get('filename_prefix', 'video')}_{episode_id}"
        )
        workflow = self.workflow or ComfyWorkflow(
            runtime_directory=self.runtime_directory
        )
        result = workflow.run(
            WorkflowRequest(
                prompt=metadata["positive_prompt"],
                image_path=Path(metadata["input_image_path"]),
                duration_seconds=int(metadata["duration_seconds"]),
                metadata=metadata,
            )
        )
        if result.output_path is None or not Path(result.output_path).exists():
            raise WorkflowError("Oluşan video dosyası bulunamadı.")
        return episode_id, render_wan_success(episode_id, Path(result.output_path))

    def prepare_input_image(self, image_file: Any) -> Path:
        source = _extract_upload_path(image_file)
        if source is None:
            raise ValueError("Başlangıç görseli zorunludur.")
        return prepare_uploaded_image(source, self.inputs_directory)

    def dashboard_model(self) -> dict[str, Any]:
        episodes = self.controller.list_episodes()
        manifests = [self._safe_manifest(eid) for eid in episodes[-8:]]
        health = self.controller.health_check()
        if self.workflow is not None and hasattr(self.workflow, "health_check"):
            health = dict(health)
            health["comfyui"] = self.workflow.health_check()
        return {
            "episodes": manifests,
            "health": health,
            "mode": self.current_options.mode.value,
        }

    def progress_model(self, episode_id: str | None = None) -> dict[str, Any]:
        snapshot = (
            self.progress_engine.snapshot()
            if hasattr(self.progress_engine, "snapshot")
            else {}
        )
        manifest = self._safe_manifest(episode_id) if episode_id else {}
        progress = manifest.get("progress", snapshot.get("overall_percent", 0))
        total = manifest.get("request", {}).get(
            "scene_count", snapshot.get("total_scenes", 0)
        )
        completed = len(
            [
                s
                for s in manifest.get("scene_states", {}).values()
                if s.get("status") == "completed"
            ]
        )
        return {
            "episode_id": episode_id or manifest.get("episode_id") or CHECKING,
            "overall_progress": progress,
            "scene_progress": snapshot.get("scene_percent", 0),
            "estimated_remaining_time": format_eta(
                snapshot.get("estimated_remaining_seconds")
            ),
            "current_stage": translate_stage(
                manifest.get("current_stage") or snapshot.get("stage")
            ),
            "current_scene": snapshot.get("current_scene") or CHECKING,
            "completed_scenes": completed or snapshot.get("completed_scenes", 0),
            "failed_scenes": snapshot.get("failed_scenes", 0),
            "queued_scenes": max(0, int(total or 0) - int(completed or 0)),
            "running_workers": 1 if manifest.get("status") == "running" else 0,
            "started_at": manifest.get("started_at") or CHECKING,
            "output_path": _first_output_path(manifest) or CHECKING,
            "status": translate_status(
                manifest.get("status")
                or ("running" if snapshot.get("is_running") else "waiting")
            ),
        }

    def _safe_manifest(self, episode_id: str | None) -> dict[str, Any]:
        if not episode_id:
            return {}
        try:
            return self.controller.get_manifest(episode_id)
        except Exception:
            return {"episode_id": episode_id, "status": "unavailable"}

    def render(self) -> Any:
        try:
            import gradio as gr  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("Studio UI için gradio kurulmalıdır.") from exc

        css = studio_css()
        with gr.Blocks(
            css=css, title="MinikFıstık Studio", theme=gr.themes.Soft()
        ) as app:
            gr.State(StudioUIState().to_dict())
            header = gr.HTML(render_header(self.dashboard_model()))
            with gr.Tabs(selected=DEFAULT_PAGE, elem_classes="studio-tabs"):
                with gr.Tab("Video Oluştur", id="Video Oluştur"):
                    gr.HTML(render_video_creator_intro())
                    inputs = self._build_creator_form(gr)
                    episode_id = gr.Textbox(label="Video kimliği", interactive=False)
                    output = gr.HTML(label="Sonuç")
                    with gr.Row(elem_classes="creator-actions"):
                        gr.Button("Geri", elem_classes="secondary-action")
                        gr.Button("Devam Et", elem_classes="secondary-action")
                    with gr.Row(elem_classes="sticky-submit"):
                        gr.Button("Kontrol Et").click(
                            self.validate_episode, inputs, output
                        )
                        gr.Button("Taslak Olarak Kaydet").click(
                            self.save_draft, inputs, [episode_id, output]
                        )
                        gr.Button("Deneme Çalıştırması").click(
                            lambda *a: self.run_episode("dry_run", *a),
                            inputs,
                            [episode_id, output],
                        )
                        gr.Button("Simülasyon").click(
                            lambda *a: self.run_episode("mock", *a),
                            inputs,
                            [episode_id, output],
                        )
                        gr.Button(
                            "Videoyu Oluştur",
                            variant="primary",
                            elem_classes="primary-produce",
                        ).click(
                            lambda *a: self.run_episode("production", *a),
                            inputs,
                            [episode_id, output],
                        )
                with gr.Tab("Videolarım", id="Videolarım"):
                    gr.HTML(
                        render_empty_page(
                            "Videolarım", "Oluşturduğun videolar burada listelenecek."
                        )
                    )
                with gr.Tab("Üretim Durumu", id="Üretim Durumu"):
                    gr.HTML(render_progress_page(self.progress_model()))
                for page in [
                    "Karakterler",
                    "Dosyalar",
                    "Hafıza",
                    "Üretim Sırası",
                    "Hazır Videolar",
                    "İşlem Kayıtları",
                    "Ayarlar",
                    "Sistem Durumu",
                    "Geliştirici",
                ]:
                    with gr.Tab(page, id=page):
                        content = (
                            render_developer_page(self.dashboard_model(), self._events)
                            if page == "Geliştirici"
                            else render_empty_page(
                                page,
                                f"{page} sayfası hazır. İçerik üretim verileri geldikçe burada görünecek.",
                            )
                        )
                        gr.HTML(content)
            gr.HTML(render_mobile_nav() + render_footer())
            app.load(lambda: render_header(self.dashboard_model()), outputs=header)
        return app

    def _build_creator_form(self, gr: Any) -> list[Any]:
        with gr.Group(elem_classes="wizard-card"):
            gr.HTML(render_wizard_progress(1))
            title = gr.Textbox(
                label="Video başlığı",
                placeholder="Örn. Minik Fıstık ile renkleri öğreniyoruz",
                info="Kısa ve anlaşılır bir başlık yaz.",
                elem_id="video-title",
            )
            topic = gr.Textbox(
                label="Videonun konusu",
                lines=3,
                placeholder="Videoda ne olmasını istediğini günlük bir dille yaz.",
                info="MinikFıstık Studio bu açıklamadan hikâye oluşturur.",
            )
        with gr.Group(elem_classes="wizard-card mobile-step"):
            gr.HTML(render_wizard_progress(2))
            characters = gr.Textbox(
                value="Minik Fıstık",
                label="Karakterler",
                info="Birden fazla karakter için her karakteri virgülle ayır.",
            )
            environment = gr.Dropdown(
                list(ENVIRONMENT_OPTIONS),
                value="Renkli bahçe",
                label="Ortam",
                info="Hikâyenin geçeceği yeri seç.",
            )
            style = gr.Dropdown(
                list(STYLE_OPTIONS),
                value="Masal kitabı",
                label="Görsel tarz",
                info="Teknik model seçmene gerek yok; sadece görünümü seç.",
            )
        with gr.Group(elem_classes="wizard-card mobile-step"):
            gr.HTML(render_wizard_progress(3))
            image_file = gr.File(
                label="Başlangıç görseli",
                file_types=[".png", ".jpg", ".jpeg", ".webp"],
                type="filepath",
            )
            gr.Markdown("Bu görsel videonun ilk karesi olarak kullanılacak.")
            movement = gr.Textbox(
                label="Hareket açıklaması",
                lines=3,
                placeholder="Karakterin hareketini birkaç cümleyle tarif et.",
                info="Örn. Minik Fıstık kameraya el sallasın ve bahçede yürüsün.",
            )
        with gr.Group(elem_classes="wizard-card mobile-step"):
            gr.HTML(render_wizard_progress(4))
            duration = gr.Dropdown(
                list(DURATION_OPTIONS),
                value="Kısa test — yaklaşık 5 saniye",
                label="Video süresi",
                info="Wan 2.2 için hızlı test kısa üretim yapar.",
            )
            export = gr.Dropdown(
                list(EXPORT_OPTIONS),
                value="YouTube yatay video",
                label="Video biçimi",
                info="Videoyu nerede kullanacağını seç.",
            )
            quality = gr.Dropdown(
                ["Hızlı Test", "Kaliteli Video"],
                value="Hızlı Test",
                label="Üretim kalitesi",
                info="Hızlı Test kısa doğrulama, Kaliteli Video daha ayrıntılı üretim içindir.",
            )
        with gr.Accordion("Gelişmiş Ayarlar", open=False):
            gr.Markdown("Bu alan normal video üretimi için gerekli değildir.")
            advanced = gr.Code(value="{}", language="json", label="Gelişmiş ayarlar")
        gr.HTML(render_wizard_progress(5))
        return [
            title,
            topic,
            image_file,
            characters,
            environment,
            style,
            movement,
            duration,
            export,
            quality,
            advanced,
        ]


def _split_lines(value: str) -> list[str]:
    return [
        line.strip() for line in value.replace(",", "\n").splitlines() if line.strip()
    ]


def _choice_value(options: dict[str, str], value: str) -> str:
    return options.get(value, value)


def _duration_minutes(value: str | int | float) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return DURATION_OPTIONS.get(value, 1.0)


def _language_code(value: str) -> str:
    return (
        "tr"
        if value.strip().lower() in {"türkçe", "turkce", "tr"}
        else value.strip() or "tr"
    )


def _duration_seconds(
    value: str | int | float, quality_preset: str = "Hızlı Test"
) -> int:
    if isinstance(value, (int, float)):
        return max(1, int(float(value)))
    mapping = {
        "Kısa test — yaklaşık 5 saniye": 5,
        "Kısa video — yaklaşık 30 saniye": 30,
        "Normal video — yaklaşık 1 dakika": 60,
        "Bölüm — yaklaşık 3 dakika": 180,
        "Uzun bölüm — yaklaşık 5 dakika": 300,
    }
    if value in mapping:
        return mapping[value]
    return 5 if quality_preset == "Hızlı Test" else 30


def build_positive_prompt(
    topic: str,
    characters: list[str],
    environment: str,
    movement_description: str,
    style_label: str,
) -> str:
    parts = [
        "children-friendly animated video",
        f"topic: {topic.strip()}",
        f"characters: {', '.join(characters)}",
        f"environment: {environment.strip() or 'Renkli bahçe'}",
        f"movement: {movement_description.strip() or 'gentle smiling movement'}",
        f"visual style: {style_label}",
        "warm, safe, colorful, educational",
    ]
    return ", ".join(part for part in parts if part)


def safe_filename_prefix(title: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "_" for ch in title).strip("_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return f"minikfistik_{cleaned or 'video'}"[:80]


def _extract_upload_path(image_file: Any) -> Path | None:
    if image_file is None:
        return None
    if isinstance(image_file, (str, Path)):
        return Path(image_file)
    name = getattr(image_file, "name", None) or getattr(image_file, "path", None)
    if name:
        return Path(str(name))
    if isinstance(image_file, dict):
        for key in ("path", "name", "orig_name"):
            if image_file.get(key):
                return Path(str(image_file[key]))
    return None


def prepare_uploaded_image(source: Path, inputs_directory: Path) -> Path:
    if not source.exists():
        raise ValueError("Başlangıç görseli bulunamadı.")
    suffix = source.suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("Başlangıç görseli PNG, JPG, JPEG veya WEBP olmalıdır.")
    if not _looks_like_image(source):
        raise ValueError("Başlangıç görseli okunabilir bir görsel dosyası olmalıdır.")
    inputs_directory.mkdir(parents=True, exist_ok=True)
    destination = inputs_directory / f"{uuid.uuid4().hex}{suffix}"
    shutil.copy2(source, destination)
    return destination


def _looks_like_image(path: Path) -> bool:
    header = path.read_bytes()[:16]
    return (
        header.startswith(b"\x89PNG\r\n\x1a\n")
        or header.startswith(b"\xff\xd8\xff")
        or header.startswith(b"RIFF")
        and header[8:12] == b"WEBP"
    )


def _first_output_path(manifest: dict[str, Any]) -> str | None:
    for value in manifest.get("export_outputs", {}).values():
        if value:
            return str(value)
    for state in manifest.get("scene_states", {}).values():
        outputs = state.get("outputs", {}) if isinstance(state, dict) else {}
        for value in outputs.values():
            if value:
                return str(value)
    return None


def render_wan_success(episode_id: str, output_path: Path) -> str:
    escaped_path = html.escape(str(output_path))
    return (
        friendly_dialog(
            "Videon hazır", f"Video kimliği: {html.escape(episode_id)}", "success"
        )
        + f'<video controls src="{escaped_path}" class="video-preview"></video>'
        + '<div class="result-actions"><button>Videoyu İzle</button><button>Dosyayı Aç</button><button>Yeni Video Oluştur</button></div>'
        + f'<p class="file-path">Dosya yolu: {escaped_path}</p>'
    )


def _json_object(value: str) -> dict[str, Any]:
    try:
        data = json.loads(value or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Gelişmiş ayarlar geçerli bir JSON nesnesi olmalıdır."
        ) from exc
    if not isinstance(data, dict):
        raise ValueError("Gelişmiş ayarlar geçerli bir JSON nesnesi olmalıdır.")
    return data


def translate_status(value: Any) -> str:
    return STATUS_TR.get(str(value) if value is not None else None, CHECKING)


def translate_stage(value: Any) -> str:
    if value is None:
        return "Bekliyor"
    return STAGE_TR.get(str(value), CHECKING)


def health_summary(health: dict[str, Any]) -> dict[str, str]:
    if not health:
        return {"system": CHECKING, "gpu": CHECKING, "provider": CHECKING}
    system = "Sistem hazır" if health.get("ok") else "Bağlantı kontrol ediliyor"
    comfy = health.get("comfyui") or {}
    providers = health.get("selected_providers") or {}
    if comfy.get("comfyui") or providers.get("comfyui"):
        provider = "ComfyUI bağlı"
    elif comfy.get("ok") is False:
        provider = "ComfyUI bağlantısı kurulamadı"
    else:
        provider = "Bağlantı kontrol ediliyor"
    gpu = (
        "GPU kullanılabilir"
        if comfy.get("gpu") or (health.get("gpu") or {}).get("ok")
        else CHECKING
    )
    return {"system": system, "gpu": gpu, "provider": provider}


def friendly_dialog(title: str, message: str, level: str = "info") -> str:
    return f'<section role="alert" class="dialog {html.escape(level)}"><strong>{html.escape(title)}</strong><p>{html.escape(message)}</p></section>'


def friendly_error(title: str, exc: Exception) -> str:
    message = (
        str(exc)
        if isinstance(exc, ValueError)
        else "Lütfen bilgileri kontrol edip tekrar deneyin. Teknik ayrıntılar işlem kayıtlarında saklandı."
    )
    return friendly_dialog(title, message, "error")


def render_production_result(result: dict[str, Any]) -> str:
    status = str(result.get("status", ""))
    if status == "completed":
        actions = '<div class="result-actions"><button>Videoyu İzle</button><button>Dosyayı Aç</button><button>Yeni Video Oluştur</button></div>'
        return (
            friendly_dialog(
                "Videon hazır",
                f"Video kimliği: {html.escape(str(result.get('episode_id', CHECKING)))}",
                "success",
            )
            + actions
        )
    if status == "failed":
        actions = '<div class="result-actions"><button>Tekrar Dene</button><button>İşlem Kayıtlarını Gör</button></div>'
        return (
            friendly_dialog(
                "Video oluşturulamadı",
                "Üretim tamamlanamadı. İstersen tekrar deneyebilirsin.",
                "error",
            )
            + actions
        )
    return friendly_dialog(
        "Üretim başlatıldı",
        f"Video kimliği: {html.escape(str(result.get('episode_id', CHECKING)))} · Durum: {translate_status(status)}",
        "success",
    )


def render_header(model: dict[str, Any]) -> str:
    health = health_summary(model.get("health", {}))
    return f'<header class="studio-header"><strong>MinikFıstık Studio</strong><span>{health["system"]}</span><span>{health["provider"]}</span><span>{health["gpu"]}</span><span>Üretim modu: {translate_status(model.get("mode"))}</span></header>'


def render_wizard_progress(active_step: int) -> str:
    items = "".join(
        f'<li class="{"active" if i == active_step else ""}"><span>{i}</span>{html.escape(label)}</li>'
        for i, label in enumerate(WIZARD_STEPS, 1)
    )
    return f'<ol class="wizard-progress" aria-label="Video oluşturma adımları">{items}</ol>'


def render_video_creator_intro() -> str:
    return f'<section class="creator-intro"><h1>Yeni Video Oluştur</h1><p>Konunu, karakterini ve başlangıç görselini seç. Gerisini MinikFıstık Studio hazırlasın.</p>{render_wizard_progress(1)}</section>'


def render_mobile_nav() -> str:
    items = "".join(
        f'<a href="#" aria-label="{label}"><span>{icon}</span>{label}</a>'
        for icon, label in MOBILE_NAV_ITEMS
    )
    return f'<nav class="mobile-bottom-nav" aria-label="Mobil gezinme">{items}</nav>'


def render_footer() -> str:
    return f'<footer class="studio-footer"><span>{FOOTER_SIGNATURE}</span></footer>'


def render_progress_page(progress: dict[str, Any]) -> str:
    stages = "".join(
        f'<li class="timeline-item"><span class="dot"></span><strong>{label}</strong><small>{translate_status("completed") if label == progress.get("current_stage") else translate_status("waiting")}</small></li>'
        for _, label in PIPELINE_STAGES
    )
    return f"""
<section class="progress-page"><h1>Üretim Durumu</h1><p>Videonun hazırlanma adımlarını buradan takip edebilirsin.</p><div class="progress-summary"><article><span>Genel ilerleme</span><strong>{html.escape(str(progress.get("overall_progress", 0)))}%</strong></article><article><span>Şu anki işlem</span><strong>{html.escape(str(progress.get("current_stage", CHECKING)))}</strong></article><article><span>Şu anki sahne</span><strong>{html.escape(str(progress.get("current_scene", CHECKING)))}</strong></article><article><span>Tahmini kalan süre</span><strong>{html.escape(str(progress.get("estimated_remaining_time", CHECKING)))}</strong></article><article><span>Tamamlanan sahneler</span><strong>{progress.get("completed_scenes", 0)}</strong></article><article><span>Başarısız sahneler</span><strong>{progress.get("failed_scenes", 0)}</strong></article><article><span>Sıradaki sahneler</span><strong>{progress.get("queued_scenes", 0)}</strong></article><article><span>Üretim başlangıç zamanı</span><strong>{html.escape(str(progress.get("started_at", CHECKING)))}</strong></article><article><span>Oluşan video dosyası</span><strong>{html.escape(str(progress.get("output_path", CHECKING)))}</strong></article></div><ol class="pipeline-timeline">{stages}</ol></section>"""


def render_empty_page(title: str, message: str) -> str:
    return f'<section class="empty-page"><h1>{html.escape(title)}</h1><p>{html.escape(message)}</p></section>'


def render_developer_page(model: dict[str, Any], events: list[dict[str, Any]]) -> str:
    payload = {"health": model.get("health", {}), "events": events[-20:]}
    return f'<section class="developer-page"><h1>Geliştirici</h1><p>Teknik yapılandırma ve JSON ayrıntıları sadece bu sayfada gösterilir.</p><pre>{html.escape(json.dumps(payload, indent=2, ensure_ascii=False))}</pre></section>'


def render_shell(
    dashboard: dict[str, Any], progress: dict[str, Any], active_page: str = DEFAULT_PAGE
) -> str:
    """Render a static shell for tests/docs without placing pipeline above creator."""
    nav = "".join(
        f'<a aria-label="{label}" class="nav-item {"active" if label == active_page else ""}"><span>{icon}</span>{label}</a>'
        for icon, label in PAGE_ITEMS
    )
    body = (
        render_video_creator_intro()
        if active_page == DEFAULT_PAGE
        else render_progress_page(progress)
    )
    return f'<div class="studio-shell">{render_header(dashboard)}<aside class="desktop-nav">{nav}</aside><main>{body}</main><aside class="summary-panel"><h2>Özet</h2><p>{CHECKING}</p></aside>{render_mobile_nav()}{render_footer()}</div>'


def studio_css() -> str:
    return """
:root{color-scheme:light dark}.gradio-container,.studio-shell{width:100%;max-width:100%;box-sizing:border-box;font:16px/1.5 Inter,ui-sans-serif,system-ui;color:var(--studio-fg,#172033);background:var(--studio-bg,#f7f8fb)}*,*:before,*:after{box-sizing:border-box}input,textarea,select,button{font-size:16px!important;min-height:44px;width:100%;max-width:100%;box-sizing:border-box}.studio-header{position:sticky;top:0;z-index:20;display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:12px 14px;background:rgba(255,255,255,.9);backdrop-filter:blur(14px);border-bottom:1px solid rgba(23,32,51,.08)}.creator-intro,.wizard-card,.progress-page,.empty-page,.developer-page,.summary-panel{border:1px solid rgba(23,32,51,.08);border-radius:20px;background:rgba(255,255,255,.92);box-shadow:0 14px 40px rgba(16,24,40,.08);padding:18px;margin:12px 0}.creator-intro h1,.progress-page h1,.empty-page h1{font-size:clamp(28px,8vw,44px);line-height:1.08;margin:0 0 8px}.creator-intro p{font-size:18px;margin:0;color:#475467}.wizard-progress{display:grid;grid-template-columns:1fr;gap:8px;padding:0;margin:16px 0;list-style:none}.wizard-progress li{display:flex;gap:10px;align-items:center;min-height:44px;padding:10px 12px;border-radius:14px;background:#eef2ff;color:#344054}.wizard-progress span{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:999px;background:white}.wizard-progress .active{background:#3157d5;color:white}.progress-summary{display:grid;grid-template-columns:1fr;gap:10px}.progress-summary article{padding:14px;border-radius:16px;background:#f2f4f7}.progress-summary strong{display:block;font-size:24px}.pipeline-timeline{list-style:none;margin:18px 0 0;padding:0;display:grid;gap:10px}.timeline-item{display:grid;grid-template-columns:18px 1fr auto;gap:10px;align-items:center;padding:12px;border-radius:14px;background:#f9fafb}.dot{width:12px;height:12px;border-radius:50%;background:#3157d5}.dialog{border-radius:16px;padding:14px;border:1px solid #7c9cff;background:#eef2ff}.dialog.error{border-color:#f97066;background:#fff1f0}.dialog.success{border-color:#12b76a;background:#ecfdf3}.result-actions{display:grid;gap:8px;margin-top:10px}.mobile-bottom-nav{position:fixed;left:0;right:0;bottom:0;z-index:30;display:grid;grid-template-columns:repeat(5,1fr);gap:2px;padding:8px 8px calc(8px + env(safe-area-inset-bottom));background:rgba(255,255,255,.96);border-top:1px solid rgba(23,32,51,.08)}.mobile-bottom-nav a{min-height:44px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-decoration:none;color:#344054;font-size:12px}.studio-footer{position:fixed;right:12px;bottom:calc(68px + env(safe-area-inset-bottom));z-index:25;font-size:12px;opacity:.72;pointer-events:none}.sticky-submit{position:sticky;bottom:calc(76px + env(safe-area-inset-bottom));z-index:10;padding:8px;border-radius:18px;background:rgba(255,255,255,.94);box-shadow:0 -12px 36px rgba(16,24,40,.12)}.primary-produce button,.primary-produce{font-size:18px!important;font-weight:700}.desktop-nav,.summary-panel{display:none}.studio-tabs{padding-bottom:132px}@media (prefers-color-scheme:dark){.gradio-container,.studio-shell{--studio-bg:#0f1115;--studio-fg:#f7f8fb}.studio-header,.creator-intro,.wizard-card,.progress-page,.empty-page,.developer-page,.summary-panel,.mobile-bottom-nav,.sticky-submit{background:rgba(24,27,35,.94);border-color:rgba(255,255,255,.1)}.creator-intro p,.mobile-bottom-nav a{color:#d0d5dd}.progress-summary article,.timeline-item{background:rgba(255,255,255,.06)}.dialog{background:rgba(49,87,213,.18)}}@media (max-width:767px){body{overflow-x:hidden}.mobile-step{display:block}.summary-panel{display:none!important}.desktop-nav{display:none!important}}@media (min-width:768px){.studio-tabs{padding-bottom:36px}.mobile-bottom-nav{display:none}.studio-footer{bottom:10px}.wizard-progress{grid-template-columns:repeat(5,minmax(0,1fr))}.progress-summary{grid-template-columns:repeat(3,minmax(0,1fr))}.pipeline-timeline{grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}.desktop-nav{display:flex;gap:6px;flex-direction:column;position:fixed;left:12px;top:76px;width:188px}.nav-item{padding:10px 12px;border-radius:14px;text-decoration:none;color:inherit}.nav-item.active,.nav-item:hover{background:#eef2ff;color:#1d3fb8}.summary-panel{display:block;position:fixed;right:12px;top:76px;width:260px}main{margin-left:210px;margin-right:284px}.creator-intro,.wizard-card,.progress-page,.empty-page,.developer-page{max-width:860px;margin-left:auto;margin-right:auto}}
"""


def create_app(controller: ProductionController | None = None) -> Any:
    """Preserve existing deployment style by returning a launchable Gradio app."""
    return StudioUIV2(controller=controller).render()


if __name__ == "__main__":  # pragma: no cover
    app = create_app()
    app.launch(
        server_name=os.getenv("STUDIO_HOST", "0.0.0.0"),
        server_port=int(os.getenv("STUDIO_PORT", "7860")),
    )
