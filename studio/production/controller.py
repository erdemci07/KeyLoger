from __future__ import annotations
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, cast
from studio.config import StudioConfig
from studio.integration.contracts import EpisodeRequest, utc_now
from studio.integration.pipeline import StudioPipeline
from studio.production.cancellation import CancellationToken
from studio.production.events import EventDispatcher
from studio.production.manifest import (
    atomic_write_json,
    load_manifest,
    new_manifest,
)
from studio.production.models import (
    ProductionEvent,
    ProductionFailure,
    ProductionMode,
    ProductionOptions,
    ProductionRequest,
    ProductionResult,
    ProductionStage,
    ProductionStatus,
    ProductionWarning,
    SceneProductionState,
)
from studio.production.recovery import detect_missing_outputs
from studio.production.state import ProductionStateMachine
from studio.production.validation import validate_final_outputs, validate_request

LOG = logging.getLogger(__name__)
STAGE_SEQUENCE = [
    ProductionStage.VALIDATING,
    ProductionStage.LOADING_MEMORY,
    ProductionStage.PLANNING,
    ProductionStage.STORYBOARDING,
    ProductionStage.DIRECTING,
    ProductionStage.COMPOSING,
    ProductionStage.PROMPTING,
    ProductionStage.QUEUEING,
    ProductionStage.RENDERING_VIDEO,
    ProductionStage.GENERATING_AUDIO,
    ProductionStage.ANIMATING,
    ProductionStage.MERGING,
    ProductionStage.EXPORTING,
    ProductionStage.FINALIZING,
]
PIPELINE_STAGE_MAP = {
    "planning": "planning",
    "storyboarding": "storyboarding",
    "directing": "directing",
    "merging": "merging",
}


class ProductionController:
    def __init__(
        self,
        *,
        config: StudioConfig | None = None,
        pipeline: StudioPipeline | None = None,
        runtime_directory: str | Path | None = None,
        **deps: Any,
    ):
        self.config = config or StudioConfig.from_env()
        runtime_root = runtime_directory or getattr(
            self.config, "production_runtime_directory", Path("runtime/production")
        )
        self.runtime_directory = Path(cast(str | Path, runtime_root))
        self.runtime_directory.mkdir(parents=True, exist_ok=True)
        self.pipeline = pipeline
        self.deps = deps
        self._lock = threading.RLock()
        self._episodes: dict[str, dict[str, Any]] = {}
        self._tokens: dict[str, CancellationToken] = {}
        self._pause: dict[str, bool] = {}
        self._shutdown = False
        self.events = EventDispatcher()

    def register_callback(self, callback: Callable[[ProductionEvent], None]):
        return self.events.register(callback)

    def _emit(self, t, eid, stage=None, scene_id=None, **payload):
        self.events.emit(
            ProductionEvent(
                t,
                eid,
                stage.value if hasattr(stage, "value") else stage,
                scene_id,
                payload,
            )
        )

    def _episode_root(self, eid):
        return self.runtime_directory / eid

    def _manifest_path(self, eid):
        return self._episode_root(eid) / "manifest.json"

    def _stable_id(self, req: EpisodeRequest):
        return (
            req.episode_id
            or f"episode-{abs(hash((req.title,req.topic,req.scene_count)))%10_000_000:07d}"
        )

    def create_episode(
        self,
        request: EpisodeRequest | ProductionRequest,
        options: ProductionOptions | None = None,
    ):
        preq = self._normalize(request, options)
        eid = preq.episode_id or self._stable_id(preq.episode)
        root = self._episode_root(eid)
        man = new_manifest(eid, preq.episode, preq.options, root)
        atomic_write_json(root / "manifest.json", man)
        with self._lock:
            self._episodes[eid] = man
            self._tokens[eid] = CancellationToken()
            self._pause[eid] = False
        self._emit("episode_created", eid)
        return eid

    def prepare_episode(self, request, options=None):
        eid = self.create_episode(request, options)
        return self.get_manifest(eid)

    def produce_episode(
        self,
        request: EpisodeRequest | ProductionRequest,
        options: ProductionOptions | None = None,
    ) -> ProductionResult:
        if self._shutdown:
            raise RuntimeError("ProductionController is shut down")
        preq = self._normalize(request, options)
        eid = preq.episode_id or self._stable_id(preq.episode)
        root = self._episode_root(eid)
        path = root / "manifest.json"
        token = CancellationToken()
        manifest = new_manifest(eid, preq.episode, preq.options, root)
        manifest["started_at"] = utc_now()
        manifest["status"] = "running"
        atomic_write_json(path, manifest)
        with self._lock:
            self._episodes[eid] = manifest
            self._tokens[eid] = token
            self._pause[eid] = False
        sm = ProductionStateMachine()
        warnings: list[ProductionWarning] = []
        failures: list[ProductionFailure] = []
        try:
            self._advance(sm, manifest, path, ProductionStage.VALIDATING)
            validate_request(preq.episode, preq.options.mode)
            for st in STAGE_SEQUENCE[1:]:
                token.throw_if_cancelled()
                self._wait_if_paused(eid, sm, manifest, path)
                self._advance(sm, manifest, path, st)
                if st == ProductionStage.EXPORTING:
                    break
            pipe = self._pipeline(preq.options, root)
            ep = EpisodeRequest(
                eid,
                preq.episode.title,
                preq.episode.topic,
                preq.episode.target_age,
                preq.episode.language,
                preq.episode.scene_count,
                preq.episode.plan,
                preq.episode.storyboard,
                str(self.runtime_directory),
                preq.options.mode == ProductionMode.DRY_RUN,
                preq.options.mode != ProductionMode.PRODUCTION,
                preq.episode.metadata,
            )
            result = pipe.run_episode_pipeline(ep)
            scenes = []
            for r in result.scene_results:
                scenes.append(r)
                ss = SceneProductionState(
                    r.scene_id,
                    r.scene_number,
                    ProductionStatus.COMPLETED,
                    ["rendering_video", "generating_audio"],
                    {
                        "video": r.video_output_path or "",
                        "audio": r.audio_output_path or "",
                    },
                )
                if r.metadata.get("animation"):
                    ss.outputs["animation"] = r.video_output_path or ""
                manifest["scene_states"][r.scene_id] = ss.to_dict()
            export_outputs = {}
            if result.export_manifest_path:
                try:
                    import json

                    ex = json.loads(Path(result.export_manifest_path).read_text())
                    export_outputs = {
                        k: str(v) for k, v in ex.get("artifacts", {}).items()
                    }
                except Exception as exc:
                    warnings.append(
                        ProductionWarning(
                            "export_manifest_warning", str(exc), "exporting"
                        )
                    )
            manifest["export_outputs"] = export_outputs
            manifest["warnings"] = [w.to_dict() for w in warnings]
            self._advance(sm, manifest, path, ProductionStage.FINALIZING)
            manifest["final_validation"] = validate_final_outputs(
                manifest,
                preq.options.strict_final_validation
                and preq.options.mode == ProductionMode.PRODUCTION,
            )
            if preq.options.save_memory_after_completion:
                manifest["memory_saved"] = self._save_memory(preq.episode, manifest)
            self._advance(sm, manifest, path, ProductionStage.COMPLETED)
            manifest.update(status="completed", completed_at=utc_now())
            self._set_progress(manifest, 100)
            atomic_write_json(path, manifest)
            self._emit("episode_completed", eid)
            return ProductionResult(
                eid,
                ProductionStatus.COMPLETED,
                str(path),
                scenes,
                export_outputs,
                warnings,
                failures,
                100.0,
            )
        except Exception as exc:
            code = getattr(exc, "code", "production_failed")
            status = (
                ProductionStatus.CANCELLED
                if code == "cancelled"
                else ProductionStatus.FAILED
            )
            fail = ProductionFailure(
                code,
                str(exc),
                manifest.get("current_stage"),
                recoverable=getattr(exc, "recoverable", False),
            )
            failures.append(fail)
            manifest["failures"].append(fail.to_dict())
            manifest["status"] = status.value
            manifest["failed_at"] = (
                utc_now() if status == ProductionStatus.FAILED else None
            )
            manifest["cancelled_at"] = (
                utc_now() if status == ProductionStatus.CANCELLED else None
            )
            atomic_write_json(path, manifest)
            self._emit(
                "episode_failed" if status == ProductionStatus.FAILED else "cancelled",
                eid,
            )
            return ProductionResult(
                eid,
                status,
                str(path),
                [],
                {},
                warnings,
                failures,
                manifest.get("progress", 0.0),
            )

    def produce_scene(
        self, episode_id: str, scene_number: int, stages: list[str] | None = None
    ):
        man = self.get_manifest(episode_id)
        sid = f"{episode_id}-scene-{scene_number:03d}"
        state = man.get("scene_states", {}).get(sid, {})
        if state.get("status") == "completed":
            return state
        out = self._episode_root(episode_id) / "scenes" / f"scene_{scene_number:03d}"
        out.mkdir(parents=True, exist_ok=True)
        outputs = {}
        for name in stages or ["video", "audio", "animation"]:
            p = out / f"{name}.mock"
            p.write_text(f"mock {name} for {sid}\n", encoding="utf-8")
            outputs[name] = str(p)
        ss = SceneProductionState(
            sid,
            scene_number,
            ProductionStatus.COMPLETED,
            stages or ["video", "audio", "animation"],
            outputs,
        )
        man.setdefault("scene_states", {})[sid] = ss.to_dict()
        atomic_write_json(self._manifest_path(episode_id), man)
        return ss.to_dict()

    def resume_episode(self, episode_id_or_request):
        eid = (
            episode_id_or_request
            if isinstance(episode_id_or_request, str)
            else self._stable_id(episode_id_or_request)
        )
        man = load_manifest(self._manifest_path(eid))
        missing = detect_missing_outputs(man)
        if missing:
            man.setdefault("warnings", []).append(
                ProductionWarning(
                    "manifest_output_disagreement",
                    f"Missing outputs: {missing}",
                    "resume",
                ).to_dict()
            )
            atomic_write_json(self._manifest_path(eid), man)
        return (
            man
            if man.get("status") == "completed"
            else self.produce_episode(
                ProductionRequest(
                    EpisodeRequest.from_dict(man["request"]),
                    ProductionOptions.from_dict(man["options"]),
                    eid,
                )
            )
        )

    def retry_episode(self, eid):
        man = self.get_manifest(eid)
        man.setdefault("retry_history", []).append(
            {"scope": "episode", "at": utc_now()}
        )
        atomic_write_json(self._manifest_path(eid), man)
        return self.resume_episode(eid)

    def retry_scene(self, eid, scene_number):
        return self.produce_scene(eid, scene_number)

    def pause_episode(self, eid):
        with self._lock:
            self._pause[eid] = True
        man = self.get_manifest(eid)
        man["status"] = "paused"
        man["current_stage"] = "paused"
        atomic_write_json(self._manifest_path(eid), man)
        self._emit("pause_requested", eid)
        return True

    def resume_paused_episode(self, eid):
        with self._lock:
            self._pause[eid] = False
        self._emit("resumed", eid)
        return self.resume_episode(eid)

    def cancel_episode(self, eid, reason="user_requested"):
        with self._lock:
            tok = self._tokens.get(eid)
        if tok:
            tok.cancel(reason)
        man = self.get_manifest(eid)
        man["status"] = "cancelled"
        man["cancelled_at"] = utc_now()
        atomic_write_json(self._manifest_path(eid), man)
        self._emit("cancellation_requested", eid)
        return True

    def get_status(self, eid):
        return self.get_manifest(eid).get("status")

    def get_progress(self, eid):
        return float(self.get_manifest(eid).get("progress", 0.0))

    def get_manifest(self, eid):
        return load_manifest(self._manifest_path(eid))

    def list_episodes(self):
        return (
            sorted(
                p.name
                for p in self.runtime_directory.iterdir()
                if (p / "manifest.json").exists()
            )
            if self.runtime_directory.exists()
            else []
        )

    def validate_request(self, request, options=None):
        return validate_request(request, (options or ProductionOptions()).mode)

    def health_check(self):
        return {
            "ok": True,
            "controller": {"ok": not self._shutdown},
            "manifest_storage": {
                "ok": self.runtime_directory.exists(),
                "path": str(self.runtime_directory),
            },
            "memory_engine": {"ok": True},
            "planner": {"ok": True},
            "storyboard_engine": {"ok": True},
            "director_engine": {"ok": True},
            "scene_composer": {"ok": True},
            "prompt_engine": {"ok": True},
            "queue": {"ok": True},
            "scheduler": {"ok": True},
            "video_engine": {"ok": True},
            "audio_engine": {"ok": True},
            "animation_engine": {"ok": True},
            "merge_export_engine": {"ok": True},
            "selected_providers": {},
            "runtime_directories": {"production": str(self.runtime_directory)},
            "optional_dependencies": {},
        }

    def shutdown(self, cancel_active: bool = False, wait: bool = False):
        with self._lock:
            self._shutdown = True
            ids = list(self._tokens)
        if cancel_active:
            for eid in ids:
                self.cancel_episode(eid, "shutdown")
        sched = getattr(
            self._pipeline(ProductionOptions(), self.runtime_directory),
            "render_scheduler",
            None,
        )
        if sched and hasattr(sched, "shutdown"):
            sched.shutdown()
        return True

    def _normalize(self, request, options):
        if isinstance(request, ProductionRequest):
            return request
        return ProductionRequest(
            request,
            options or ProductionOptions(),
            getattr(request, "episode_id", None),
        )

    def _pipeline(self, options, root):
        if self.pipeline:
            return self.pipeline
        return StudioPipeline(
            runtime_directory=root,
            dry_run=options.mode == ProductionMode.DRY_RUN,
            mock_mode=options.mode != ProductionMode.PRODUCTION,
            animation_enabled=options.animation_enabled,
            export_enabled=True,
            continue_on_optional_failure=options.continue_on_optional_failure,
            validate_outputs=False,
            **self.deps,
        )

    def _advance(self, sm, manifest, path, stage):
        sm.transition(stage)
        manifest["previous_stage"] = manifest.get("current_stage")
        manifest["current_stage"] = stage.value
        manifest["stage_history"] = sm.history
        manifest["updated_at"] = utc_now()
        if stage.value not in {"completed", "failed", "cancelled", "paused"}:
            manifest.setdefault("completed_stages", []).append(stage.value)
        self._set_progress(
            manifest,
            min(
                99,
                len([s for s in sm.history if s not in {"created"}])
                / len(STAGE_SEQUENCE)
                * 100,
            ),
        )
        atomic_write_json(path, manifest)
        self._emit("stage_started", manifest["episode_id"], stage)

    def _set_progress(self, manifest, value):
        manifest["progress"] = max(
            float(manifest.get("progress", 0.0)), round(float(value), 1)
        )

    def _wait_if_paused(self, eid, sm, manifest, path):
        while self._pause.get(eid):
            time.sleep(0.05)

    def _save_memory(self, request, manifest):
        mem = self.deps.get("memory_engine")
        if mem and hasattr(mem, "save_episode_memory"):
            try:
                mem.save_episode_memory(
                    {
                        "episode_id": manifest["episode_id"],
                        "title": request.title,
                        "topic": request.topic,
                    }
                )
                return True
            except Exception as exc:
                manifest.setdefault("warnings", []).append(
                    ProductionWarning(
                        "memory_save_failed", str(exc), "finalizing"
                    ).to_dict()
                )
        return False
