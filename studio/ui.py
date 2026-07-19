"""Production-ready Gradio Studio UI v2 for MinikFistik Studio.

The module intentionally keeps orchestration inside :class:`ProductionController`.
UI callbacks translate form state into controller requests, poll manifests/progress,
and render browser-friendly view models without duplicating production logic.
"""

from __future__ import annotations

from dataclasses import dataclass
import html
import json
import threading
from typing import Any

from studio.integration.contracts import EpisodeRequest
from studio.production import ProductionController, ProductionMode, ProductionOptions
from studio.progress import ProgressEngine, format_eta

PIPELINE_STAGES = (
    "memory",
    "planning",
    "storyboard",
    "direction",
    "composition",
    "prompt",
    "video",
    "audio",
    "animation",
    "merge",
    "export",
)
SIDEBAR_ITEMS = (
    ("📊", "Dashboard"),
    ("🎬", "Episodes"),
    ("🏭", "Production"),
    ("🧸", "Characters"),
    ("🗂️", "Assets"),
    ("🧠", "Memory"),
    ("🧾", "Queue"),
    ("📦", "Exports"),
    ("📜", "Logs"),
    ("⚙️", "Settings"),
    ("💚", "Health"),
    ("🛠️", "Developer"),
)


@dataclass(frozen=True)
class StudioUIState:
    """Serializable UI selection state shared by page callbacks."""

    page: str = "Dashboard"
    selected_episode: str | None = None
    selected_item_type: str = "studio"
    selected_item_id: str | None = None
    theme: str = "dark"

    def to_dict(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "selected_episode": self.selected_episode,
            "selected_item_type": self.selected_item_type,
            "selected_item_id": self.selected_item_id,
            "theme": self.theme,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "StudioUIState":
        if not data:
            return cls()
        return cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})


class StudioUIV2:
    """Thin Gradio UI adapter for :class:`ProductionController`."""

    def __init__(
        self,
        controller: ProductionController | None = None,
        progress_engine: ProgressEngine | None = None,
    ) -> None:
        self.controller = controller or ProductionController()
        self.progress_engine = progress_engine or ProgressEngine()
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
        duration: int | float,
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
        metadata = {
            "duration_minutes": float(duration or 0),
            "characters": _split_lines(characters),
            "environment": environment,
            "learning_goals": _split_lines(learning_goals),
            "style_preset": style_preset,
            "voice_preset": voice_preset,
            "animation_preset": animation_preset,
            "export_profile": export_profile,
            "advanced_settings": _json_object(advanced_settings),
        }
        scene_count = max(1, min(24, round(float(duration or 1) * 2)))
        return EpisodeRequest(
            episode_id="",
            title=title.strip(),
            topic=topic.strip(),
            target_age=age_range.strip() or "4-6",
            language=language.strip() or "en",
            scene_count=scene_count,
            metadata=metadata,
        )

    def validate_episode(self, *args: Any) -> str:
        request = self.build_episode_request(*args)
        self.controller.validate_request(
            request, ProductionOptions(mode=ProductionMode.DRY_RUN)
        )
        return friendly_dialog(
            "Episode is valid",
            "The request can be produced by ProductionController.",
            "success",
        )

    def save_draft(self, *args: Any) -> tuple[str, str]:
        request = self.build_episode_request(*args)
        episode_id = self.controller.create_episode(
            request, ProductionOptions(mode=ProductionMode.DRY_RUN)
        )
        return episode_id, friendly_dialog(
            "Draft saved", f"Episode draft `{episode_id}` is ready.", "success"
        )

    def run_episode(self, mode: str, *args: Any) -> tuple[str, str]:
        request = self.build_episode_request(*args)
        result = self.controller.produce_episode(
            request,
            ProductionOptions(mode=ProductionMode(mode), animation_enabled=True),
        )
        return result.episode_id, render_production_result(result.to_dict())

    def dashboard_model(self) -> dict[str, Any]:
        episodes = self.controller.list_episodes()
        manifests = [self._safe_manifest(eid) for eid in episodes[-8:]]
        completed = sum(1 for m in manifests if m.get("status") == "completed")
        failed = sum(1 for m in manifests if m.get("status") == "failed")
        health = self.controller.health_check()
        return {
            "episodes": manifests,
            "completed_today": completed,
            "failed_today": failed,
            "health": health,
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
            "overall_progress": progress,
            "scene_progress": snapshot.get("scene_percent", 0),
            "estimated_remaining_time": format_eta(
                snapshot.get("estimated_remaining_seconds")
            ),
            "current_stage": manifest.get("current_stage") or snapshot.get("stage"),
            "current_scene": snapshot.get("current_scene"),
            "completed_scenes": completed or snapshot.get("completed_scenes", 0),
            "failed_scenes": snapshot.get("failed_scenes", 0),
            "queued_scenes": max(0, int(total or 0) - int(completed or 0)),
            "running_workers": 1 if manifest.get("status") == "running" else 0,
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
        except (
            ImportError
        ) as exc:  # pragma: no cover - exercised only without optional UI dep
            raise RuntimeError("Install gradio to launch Studio UI v2") from exc

        css = studio_css()
        with gr.Blocks(
            css=css, title="MinikFistik Studio", theme=gr.themes.Soft()
        ) as app:
            gr.State(StudioUIState().to_dict())
            gr.HTML(
                render_shell(self.dashboard_model(), self.progress_model(), "Dashboard")
            )
            with gr.Tab("Episode Creator"):
                title = gr.Textbox(label="Episode title", elem_id="episode-title")
                topic = gr.Textbox(label="Topic")
                age = gr.Dropdown(
                    ["2-4", "4-6", "6-8", "8-10"], value="4-6", label="Age range"
                )
                duration = gr.Slider(1, 12, value=3, step=1, label="Duration")
                language = gr.Textbox(value="en", label="Target language")
                characters = gr.Textbox(
                    value="MinikFistik", lines=3, label="Characters"
                )
                environment = gr.Textbox(value="classroom", label="Environment")
                goals = gr.Textbox(lines=3, label="Learning goals")
                style = gr.Dropdown(
                    ["storybook", "3d_animation", "2d_cartoon", "watercolor"],
                    value="storybook",
                    label="Style preset",
                )
                voice = gr.Dropdown(
                    ["warm_narrator", "child_friendly", "energetic"],
                    value="warm_narrator",
                    label="Voice preset",
                )
                animation = gr.Dropdown(
                    ["gentle", "expressive", "minimal"],
                    value="gentle",
                    label="Animation preset",
                )
                export = gr.Dropdown(
                    ["youtube", "youtube_shorts", "archive"],
                    value="youtube",
                    label="Export profile",
                )
                advanced = gr.Code(
                    value="{}", language="json", label="Advanced settings"
                )
                episode_id = gr.Textbox(label="Episode ID")
                output = gr.HTML(label="Studio response")
                inputs = [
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
                with gr.Row():
                    gr.Button("Validate").click(self.validate_episode, inputs, output)
                    gr.Button("Save Draft").click(
                        self.save_draft, inputs, [episode_id, output]
                    )
                    gr.Button("Dry Run").click(
                        lambda *a: self.run_episode("dry_run", *a),
                        inputs,
                        [episode_id, output],
                    )
                    gr.Button("Mock Run").click(
                        lambda *a: self.run_episode("mock", *a),
                        inputs,
                        [episode_id, output],
                    )
                    gr.Button("Produce Episode", variant="primary").click(
                        lambda *a: self.run_episode("production", *a),
                        inputs,
                        [episode_id, output],
                    )
            gr.HTML('<div class="brand-signature">AI Production Engine • faruk07</div>')
        return app


def _split_lines(value: str) -> list[str]:
    return [
        line.strip() for line in value.replace(",", "\n").splitlines() if line.strip()
    ]


def _json_object(value: str) -> dict[str, Any]:
    data = json.loads(value or "{}")
    if not isinstance(data, dict):
        raise ValueError("Advanced settings must be a JSON object.")
    return data


def friendly_dialog(title: str, message: str, level: str = "info") -> str:
    return f'<section role="alert" class="dialog {html.escape(level)}"><strong>{html.escape(title)}</strong><p>{html.escape(message)}</p></section>'


def render_production_result(result: dict[str, Any]) -> str:
    warnings = "".join(
        f"<li>{html.escape(w.get('message', 'warning'))}</li>"
        for w in result.get("warnings", [])
    )
    return friendly_dialog(
        "Production finished",
        f"Status: {result.get('status')} · Progress: {result.get('progress')}%",
    ) + (f"<ul>{warnings}</ul>" if warnings else "")


def render_shell(
    dashboard: dict[str, Any], progress: dict[str, Any], active_page: str
) -> str:
    nav = "".join(
        f'<button aria-label="Open {label}" class="nav-item {"active" if label == active_page else ""}"><span>{icon}</span>{label}</button>'
        for icon, label in SIDEBAR_ITEMS
    )
    stages = "".join(
        f'<article class="stage-card" aria-label="Pipeline stage {s}"><b>{s.title()}</b><progress value="{progress.get("overall_progress", 0)}" max="100"></progress><small>{html.escape(str(progress.get("current_stage") or "waiting"))}</small></article>'
        for s in PIPELINE_STAGES
    )
    return f"""
<div class="studio-shell" data-theme="dark">
  <aside class="sidebar" aria-label="Studio sections"><h1>MinikFistik</h1>{nav}</aside>
  <main class="workspace" tabindex="0"><header class="topbar"><b>MinikFistik Studio</b><span>Current episode: {len(dashboard.get("episodes", []))}</span><span>Mode: dry_run</span><span>GPU: Ready</span><span>VRAM: Auto</span><span>CPU/RAM: Normal</span><button aria-label="Switch theme">◐</button><button aria-label="Open settings">⚙</button><button aria-label="Open notifications">🔔</button></header><section class="hero"><h2>{html.escape(active_page)}</h2><p>Operate the complete production pipeline through ProductionController.</p></section><section class="stats"><article>Completed today<b>{dashboard.get("completed_today", 0)}</b></article><article>Failed today<b>{dashboard.get("failed_today", 0)}</b></article><article>Average render time<b>Auto</b></article><article>Storage usage<b>Runtime</b></article></section><section class="pipeline">{stages}</section></main>
  <aside class="inspector" aria-label="Inspector panel"><h2>Inspector</h2><pre>{html.escape(json.dumps(progress, indent=2))}</pre></aside>
  <footer class="statusbar"><span>Mode: dry_run</span><span>Provider: connected</span><span>GPU</span><span>FPS: auto</span><span>Queue: {progress.get("queued_scenes", 0)}</span><span>v2</span><span class="brand-signature">AI Production Engine • faruk07</span></footer>
</div>"""


def studio_css() -> str:
    return """
.studio-shell{display:grid;grid-template-columns:240px minmax(0,1fr)320px;grid-template-rows:1fr 36px;min-height:78vh;background:var(--studio-bg,#0f1115);color:var(--studio-fg,#f7f8fb);font:14px/1.5 Inter,ui-sans-serif,system-ui;border-radius:22px;overflow:hidden}.sidebar,.inspector{padding:18px;background:rgba(255,255,255,.04);border-color:rgba(255,255,255,.08)}.sidebar{border-right:1px solid}.inspector{border-left:1px solid;overflow:auto}.nav-item{width:100%;border:0;border-radius:12px;margin:3px 0;padding:10px;text-align:left;background:transparent;color:inherit;cursor:pointer}.nav-item:focus-visible,.nav-item:hover,.active{outline:2px solid #7c9cff;background:rgba(124,156,255,.16)}.workspace{padding:18px 20px 52px;overflow:auto}.topbar,.statusbar{display:flex;gap:14px;align-items:center;flex-wrap:wrap}.topbar{position:sticky;top:0;z-index:2;padding:10px 12px;border-radius:16px;background:rgba(255,255,255,.08);backdrop-filter:blur(14px)}.hero,.stats article,.stage-card{border:1px solid rgba(255,255,255,.09);border-radius:18px;background:rgba(255,255,255,.05);box-shadow:0 14px 42px rgba(0,0,0,.16);padding:16px;margin-top:14px}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.stats b{display:block;font-size:24px}.pipeline{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}.stage-card{transition:transform .18s ease,background .18s ease}.stage-card:hover{transform:translateY(-2px);background:rgba(255,255,255,.08)}.stage-card progress{width:100%}.statusbar{grid-column:1/-1;grid-row:2;padding:6px 12px;background:rgba(0,0,0,.22);font-size:12px}.brand-signature{margin-left:auto;opacity:.78;white-space:nowrap}.dialog{border-radius:14px;padding:12px 14px;border:1px solid #7c9cff;background:rgba(124,156,255,.12)}@media (prefers-color-scheme:light){.studio-shell{--studio-bg:#f7f8fb;--studio-fg:#171923}.sidebar,.inspector,.hero,.stats article,.stage-card,.topbar{background:rgba(255,255,255,.84);border-color:rgba(20,24,36,.09)}.statusbar{background:#eef1f7}}@media (max-width:1050px){.studio-shell{grid-template-columns:80px 1fr}.sidebar h1,.nav-item{font-size:0}.nav-item span{font-size:18px}.inspector{display:none}.stats{grid-template-columns:repeat(2,1fr)}}@media (max-width:720px){.studio-shell{grid-template-columns:1fr}.sidebar{display:flex;overflow:auto;border-right:0}.workspace{padding-bottom:78px}.brand-signature{width:100%;text-align:right}.stats{grid-template-columns:1fr}}
"""


def create_app(controller: ProductionController | None = None) -> Any:
    """Preserve existing deployment style by returning a launchable Gradio app."""
    return StudioUIV2(controller=controller).render()


if __name__ == "__main__":  # pragma: no cover
    create_app().launch()
