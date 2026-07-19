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
import threading
from typing import Any

from studio.integration.contracts import EpisodeRequest
from studio.production import ProductionController, ProductionMode, ProductionOptions
from studio.progress import ProgressEngine, format_eta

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
    "Ses ve Anlatım",
    "Video Ayarları",
    "Kontrol ve Üretim",
)
PIPELINE_STAGES = (
    ("loading_memory", "Hafıza"),
    ("planning", "Planlama"),
    ("storyboarding", "Hikâye"),
    ("directing", "Yönetmenlik"),
    ("composing", "Sahne Tasarımı"),
    ("prompting", "Prompt Hazırlama"),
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
    ) -> None:
        self.controller = controller or ProductionController()
        self.progress_engine = progress_engine or ProgressEngine()
        self.current_options = ProductionOptions(mode=ProductionMode.DRY_RUN)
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
        age_range: str,
        duration_label: str | int | float,
        language: str,
        characters: str,
        environment: str,
        learning_goals: str,
        style_preset: str,
        voice_preset: str,
        animation_preset: str,
        export_profile: str,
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
        duration_minutes = _duration_minutes(duration_label)
        metadata = {
            "duration_minutes": duration_minutes,
            "duration_label": str(duration_label),
            "characters": character_list,
            "environment": environment.strip() or "Renkli bahçe",
            "learning_goals": _split_lines(learning_goals),
            "style_preset": _choice_value(STYLE_OPTIONS, style_preset),
            "voice_preset": _choice_value(VOICE_OPTIONS, voice_preset),
            "animation_preset": _choice_value(ANIMATION_OPTIONS, animation_preset),
            "export_profile": _choice_value(EXPORT_OPTIONS, export_profile),
            "advanced_settings": _json_object(advanced_settings),
        }
        scene_count = max(1, min(24, round(duration_minutes * 2)))
        return EpisodeRequest(
            episode_id="",
            title=title,
            topic=topic,
            target_age=age_range.replace("yaş", "").strip() or "4–6",
            language=_language_code(language),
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
            result = self.controller.produce_episode(request, self.current_options)
            return result.episode_id, render_production_result(result.to_dict())
        except Exception as exc:
            return "", friendly_error("Video üretimi başlatılamadı", exc)

    def dashboard_model(self) -> dict[str, Any]:
        episodes = self.controller.list_episodes()
        manifests = [self._safe_manifest(eid) for eid in episodes[-8:]]
        health = self.controller.health_check()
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
                label="Video konusu",
                lines=3,
                placeholder="Videoda ne anlatılmasını istediğini birkaç cümleyle yaz.",
                info="MinikFıstık Studio bu açıklamadan hikâye oluşturur.",
            )
            age = gr.Dropdown(
                list(AGE_OPTIONS),
                value="4–6 yaş",
                label="Hedef yaş grubu",
                info="Videonun anlatım dilini çocuğun yaşına göre ayarlar.",
            )
            duration = gr.Dropdown(
                list(DURATION_OPTIONS),
                value="Normal video — yaklaşık 1 dakika",
                label="Süre",
                info="Başlangıç için kısa video ya da normal video önerilir.",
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
            goals = gr.Textbox(
                label="Öğrenme hedefi",
                lines=2,
                placeholder="Örn. Üç ana rengi tanısın.",
                info="İstersen boş bırakabilirsin.",
            )
        with gr.Group(elem_classes="wizard-card mobile-step"):
            gr.HTML(render_wizard_progress(3))
            language = gr.Dropdown(
                ["Türkçe", "İngilizce"],
                value="Türkçe",
                label="Dil",
                info="Varsayılan dil Türkçe'dir.",
            )
            voice = gr.Dropdown(
                list(VOICE_OPTIONS),
                value="Sıcak anlatıcı",
                label="Ses tarzı",
                info="Anlatıcının duygusunu seç.",
            )
        with gr.Group(elem_classes="wizard-card mobile-step"):
            gr.HTML(render_wizard_progress(4))
            style = gr.Dropdown(
                list(STYLE_OPTIONS),
                value="Masal kitabı",
                label="Görsel tarz",
                info="Teknik model seçmene gerek yok; sadece görünümü seç.",
            )
            animation = gr.Dropdown(
                list(ANIMATION_OPTIONS),
                value="Yumuşak hareketler",
                label="Hareket tarzı",
                info="Karakterlerin ne kadar hareketli olacağını belirler.",
            )
            export = gr.Dropdown(
                list(EXPORT_OPTIONS),
                value="YouTube yatay video",
                label="Video formatı",
                info="Videoyu nerede kullanacağını seç.",
            )
        with gr.Accordion("Gelişmiş Ayarlar", open=False):
            gr.Markdown("Bu alan normal video üretimi için gerekli değildir.")
            advanced = gr.Code(value="{}", language="json", label="Gelişmiş ayarlar")
        gr.HTML(render_wizard_progress(5))
        return [
            title,
            topic,
            age,
            duration,
            language,
            characters,
            environment,
            goals,
            style,
            voice,
            animation,
            export,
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
    providers = health.get("selected_providers") or {}
    provider = (
        "ComfyUI bağlı" if providers.get("comfyui") else "Bağlantı kontrol ediliyor"
    )
    gpu = "GPU kullanılabilir" if (health.get("gpu") or {}).get("ok") else CHECKING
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
    return f'<section class="creator-intro"><h1>Yeni Video Oluştur</h1><p>Konunu ve karakterlerini seç, gerisini MinikFıstık Studio hazırlasın.</p>{render_wizard_progress(1)}</section>'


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
<section class="progress-page"><h1>Üretim Durumu</h1><p>Videonun hazırlanma adımlarını buradan takip edebilirsin.</p><div class="progress-summary"><article><span>Genel ilerleme</span><strong>{html.escape(str(progress.get("overall_progress", 0)))}%</strong></article><article><span>Şu anki adım</span><strong>{html.escape(str(progress.get("current_stage", CHECKING)))}</strong></article><article><span>Şu anki sahne</span><strong>{html.escape(str(progress.get("current_scene", CHECKING)))}</strong></article><article><span>Kalan süre</span><strong>{html.escape(str(progress.get("estimated_remaining_time", CHECKING)))}</strong></article><article><span>Tamamlanan sahneler</span><strong>{progress.get("completed_scenes", 0)}</strong></article><article><span>Başarısız sahneler</span><strong>{progress.get("failed_scenes", 0)}</strong></article><article><span>Sıradaki sahneler</span><strong>{progress.get("queued_scenes", 0)}</strong></article></div><ol class="pipeline-timeline">{stages}</ol></section>"""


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
