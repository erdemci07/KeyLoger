"""Lightweight production pipeline integration orchestrator."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any
import logging

from studio.audio.audio_engine import AudioEngine
from studio.animation import AnimationEngine
from studio.director_engine import DirectorEngine
from studio.progress import ProgressEngine
from studio.export import MergeEngine
from studio.prompt_engine import PromptEngine
from studio.queue_manager import QueueManager, RenderJob as QueueRenderJob
from studio.scene_composer import SceneComposer
from studio.storyboard_engine import (
    SceneCamera,
    SceneDialogue,
    SceneEmotion,
    SceneLearningGoal,
    SceneTiming,
    StoryboardEngine,
)

from .adapters import (
    director_to_scene_composer_input,
    scene_package_to_audio_request,
    scene_package_to_prompt_context,
    scene_package_to_video_request,
    to_dict,
)
from .contracts import (
    EpisodeRequest,
    PIPELINE_VERSION,
    PipelineContext,
    PipelineErrorInfo,
    PipelineResult,
    PipelineStatus,
    ScenePipelineResult,
    PipelineWarning,
    utc_now,
)
from .validation import (
    atomic_write_json,
    fingerprint,
    load_manifest,
    new_manifest,
    scene_id,
)

LOG = logging.getLogger(__name__)


class StudioPipeline:
    """Dependency-injected orchestrator proving engine contract compatibility."""

    def __init__(
        self,
        *,
        planner: Any = None,
        memory_engine: Any = None,
        storyboard_engine: Any = None,
        director_engine: Any = None,
        scene_composer: Any = None,
        prompt_engine: Any = None,
        queue_manager: Any = None,
        render_scheduler: Any = None,
        video_engine: Any = None,
        audio_engine: Any = None,
        progress_engine: Any = None,
        animation_engine: Any = None,
        animation_enabled: bool = False,
        export_enabled: bool = False,
        merge_engine: Any = None,
        runtime_directory: str | Path = "runtime/pipeline",
        dry_run: bool = True,
        mock_mode: bool = True,
        continue_on_optional_failure: bool = True,
        max_scene_retries: int = 1,
        validate_outputs: bool = False,
        strict_contracts: bool = True,
    ) -> None:
        self.planner = planner
        self.memory_engine = memory_engine
        self.storyboard_engine = storyboard_engine or StoryboardEngine()
        self.director_engine = director_engine or DirectorEngine()
        self.scene_composer = scene_composer or SceneComposer()
        self.prompt_engine = prompt_engine or PromptEngine()
        self.queue_manager = queue_manager or QueueManager(
            Path(runtime_directory) / "queue.json", auto_load=False
        )
        self.render_scheduler = render_scheduler
        self.video_engine = video_engine
        self.audio_engine = audio_engine or AudioEngine(
            output_directory=Path(runtime_directory) / "audio",
            cache_directory=Path(runtime_directory) / "audio_cache",
        )
        self.progress_engine = progress_engine or ProgressEngine(
            Path(runtime_directory) / "progress.json"
        )
        self.animation_engine = animation_engine or AnimationEngine(
            output_directory=Path(runtime_directory) / "animation"
        )
        self.animation_enabled = animation_enabled
        self.export_enabled = export_enabled
        self.merge_engine = merge_engine or MergeEngine(
            output_root=Path(runtime_directory) / "output"
        )
        self.runtime_directory = Path(runtime_directory)
        self.dry_run = dry_run
        self.mock_mode = mock_mode
        self.continue_on_optional_failure = continue_on_optional_failure
        self.max_scene_retries = max_scene_retries
        self.validate_outputs = validate_outputs
        self.strict_contracts = strict_contracts
        self._lock = RLock()

    def prepare_episode(self, request: EpisodeRequest) -> PipelineContext:
        fp = fingerprint(
            {
                "dry_run": (
                    request.dry_run if request.dry_run is not None else self.dry_run
                ),
                "mock_mode": (
                    request.mock_mode
                    if request.mock_mode is not None
                    else self.mock_mode
                ),
                "max_scene_retries": self.max_scene_retries,
                "pipeline_version": PIPELINE_VERSION,
                "animation_enabled": self.animation_enabled,
                "export_enabled": self.export_enabled,
            }
        )
        root = (
            Path(request.output_directory or self.runtime_directory)
            / request.episode_id
        )
        ctx = PipelineContext(request, root, root / "manifest.json", fp)
        ctx.runtime_directory.mkdir(parents=True, exist_ok=True)
        return ctx

    def run_episode_pipeline(self, request: EpisodeRequest) -> PipelineResult:
        with self._lock:
            ctx = self.prepare_episode(request)
            manifest = new_manifest(request.episode_id, ctx.configuration_fingerprint)
            atomic_write_json(ctx.manifest_path, manifest)
            warnings: list[PipelineWarning] = []
            errors: list[PipelineErrorInfo] = []
            results: list[ScenePipelineResult] = []
            try:
                self.progress_engine.start_episode(request.scene_count)
                self._stage("planning", manifest, ctx)
                memory_context = self._memory_context(request)
                ctx.memory_context = memory_context
                plan = request.plan or self._plan(request, memory_context)
                self._stage("storyboarding", manifest, ctx)
                storyboard = request.storyboard or self._storyboard(request, plan)
                scenes = list(
                    getattr(storyboard, "scenes", to_dict(storyboard).get("scenes", []))
                )
                self.progress_engine.start_episode(len(scenes))
                self._stage("directing", manifest, ctx)
                director_plan = self.director_engine.direct_storyboard(
                    {"scenes": [to_dict(s) for s in scenes]}
                )
                directed = list(getattr(director_plan, "scenes", []))
                for index, scene in enumerate(scenes, start=1):
                    try:
                        results.append(
                            self.run_scene_pipeline(
                                ctx,
                                scene,
                                (
                                    directed[index - 1]
                                    if index - 1 < len(directed)
                                    else {}
                                ),
                                manifest,
                            )
                        )
                    except Exception as exc:
                        LOG.exception("Scene pipeline failed")
                        err = PipelineErrorInfo(
                            "scene_failed",
                            str(exc),
                            "scene",
                            scene_id(request.episode_id, index),
                            True,
                        )
                        errors.append(err)
                        manifest["errors"].append(err.to_dict())
                        manifest["failed_scenes"].append(index)
                        self.progress_engine.fail_scene(index, exc)
                status = (
                    PipelineStatus.COMPLETED
                    if results and len(results) == len(scenes) and not errors
                    else PipelineStatus.PARTIAL if results else PipelineStatus.FAILED
                )
                export_manifest_path = None
                if status == PipelineStatus.COMPLETED and self.export_enabled:
                    self._stage("merging", manifest, ctx)
                    export_manifest = self.merge_engine.export_episode(
                        request.episode_id,
                        request.title,
                        scenes=results,
                        profile=request.metadata.get("export_profile", "youtube"),
                        language=request.language,
                    )
                    export_manifest_path = str(
                        ctx.runtime_directory.parent
                        / "output"
                        / request.episode_id
                        / "manifest.json"
                    )
                    manifest["export"] = export_manifest
                if status == PipelineStatus.COMPLETED:
                    self.progress_engine.complete_episode(ctx.runtime_directory)
                elif errors:
                    self.progress_engine.fail_episode(errors[-1].message)
                manifest.update(
                    {
                        "status": status.value,
                        "updated_at": utc_now(),
                        "scene_results": [r.to_dict() for r in results],
                        "warnings": [w.to_dict() for w in warnings],
                        "errors": [e.to_dict() for e in errors],
                    }
                )
                atomic_write_json(ctx.manifest_path, manifest)
                return PipelineResult(
                    request.episode_id,
                    status,
                    results,
                    str(ctx.manifest_path),
                    export_manifest_path,
                    warnings,
                    errors,
                    list(manifest["completed_stages"]),
                )
            except Exception as exc:
                LOG.exception("Episode pipeline failed")
                err = PipelineErrorInfo(
                    "pipeline_failed", str(exc), "episode", recoverable=True
                )
                manifest["errors"].append(err.to_dict())
                manifest["status"] = PipelineStatus.FAILED.value
                manifest["updated_at"] = utc_now()
                atomic_write_json(ctx.manifest_path, manifest)
                self.progress_engine.fail_episode(exc)
                return PipelineResult(
                    request.episode_id,
                    PipelineStatus.FAILED,
                    results,
                    str(ctx.manifest_path),
                    None,
                    warnings,
                    [err],
                )

    def run_scene_pipeline(
        self,
        ctx: PipelineContext,
        storyboard_scene: Any,
        director_scene: Any,
        manifest: dict[str, Any] | None = None,
    ) -> ScenePipelineResult:
        number = int(
            getattr(
                storyboard_scene,
                "scene_number",
                to_dict(storyboard_scene).get("scene_number", 1),
            )
        )
        sid = scene_id(ctx.request.episode_id, number)
        self.progress_engine.start_scene(number, f"Scene {number} started")
        plan = director_to_scene_composer_input(storyboard_scene, director_scene)
        package = self.prepare_scene(
            ctx.request.episode_id, number, storyboard_scene, plan
        )
        prompt_pkg = self._prompt(package, ctx.request)
        video_path = self.generate_scene_video(
            package, prompt_pkg, ctx.runtime_directory
        )
        self.progress_engine.update_scene_progress(70, "Video completed")
        audio_result = self.generate_scene_audio(package, ctx.runtime_directory)
        animation_pkg = None
        final_video_path = str(video_path)
        if self.animation_enabled:
            self.progress_engine.update_scene_progress(75, "Preparing animation")
            animation_pkg = self.animation_engine.animate_scene(
                package,
                video_path,
                audio_result,
                output_path=ctx.runtime_directory
                / "animation"
                / ctx.request.episode_id
                / "scenes"
                / f"scene_{number:03d}"
                / "animated_scene.mp4",
            )
            final_video_path = animation_pkg.animated_video_path
            self.progress_engine.update_scene_progress(90, "Animation completed")
        result = ScenePipelineResult(
            ctx.request.episode_id,
            sid,
            number,
            PipelineStatus.COMPLETED,
            float(getattr(package, "estimated_duration", 0)),
            getattr(prompt_pkg, "full_positive_prompt", str(prompt_pkg)),
            getattr(prompt_pkg, "full_negative_prompt", ""),
            final_video_path,
            getattr(audio_result, "scene_wav_path", None),
            [
                PipelineWarning("audio_warning", w, "generating_audio", sid)
                for w in getattr(audio_result, "warnings", ())
            ],
            [],
            {
                "audio_request": scene_package_to_audio_request(
                    package, ctx.runtime_directory
                ),
                "animation": animation_pkg.to_dict() if animation_pkg else None,
            },
        )
        self.progress_engine.complete_scene(number, result.duration_seconds)
        if manifest is not None:
            manifest["completed_scenes"].append(number)
            manifest["video_outputs"][sid] = result.video_output_path
            if animation_pkg:
                manifest.setdefault("animation_outputs", {})[
                    sid
                ] = animation_pkg.animated_video_path
            manifest["audio_outputs"][sid] = result.audio_output_path
            manifest["scene_results"] = [
                *manifest.get("scene_results", []),
                result.to_dict(),
            ]
            manifest["updated_at"] = utc_now()
            atomic_write_json(ctx.manifest_path, manifest)
        return result

    def prepare_scene(
        self,
        episode_id: str,
        scene_number: int,
        storyboard_scene: Any,
        director_plan: Any,
    ) -> Any:
        return self.scene_composer.compose_scene(
            episode_id, scene_number, storyboard_scene, director_plan
        )

    def enqueue_scene_video(
        self, package: Any, prompt_pkg: Any, output_dir: str | Path
    ) -> QueueRenderJob:
        req = scene_package_to_video_request(package, prompt_pkg, output_dir)
        job = QueueRenderJob(
            job_id=f"{req.scene_id}:video",
            episode_id=getattr(package, "episode_id"),
            scene_number=int(getattr(package, "scene_number")),
            input_image=str(req.image_path),
            prompt=req.prompt,
            negative_prompt=req.negative_prompt,
            retry_count=req.max_retries,
            output_path=req.metadata.get("output_path"),
        )
        return self.queue_manager.enqueue(job)

    def generate_scene_video(
        self, package: Any, prompt_pkg: Any, output_dir: str | Path
    ) -> Path:
        req = scene_package_to_video_request(package, prompt_pkg, output_dir)
        target = Path(req.metadata["output_path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        if self.dry_run or self.mock_mode or self.video_engine is None:
            target.write_bytes(b"mock-video")
            return target
        return Path(self.video_engine.render_scene(req))

    def generate_scene_audio(self, package: Any, output_dir: str | Path) -> Any:
        if hasattr(self.audio_engine, "output_directory"):
            self.audio_engine.output_directory = Path(output_dir) / "audio"
        return self.audio_engine.generate_scene_audio(package, resume=False)

    def resume_episode(self, request: EpisodeRequest) -> PipelineResult:
        ctx = self.prepare_episode(request)
        manifest = load_manifest(
            ctx.manifest_path, request.episode_id, ctx.configuration_fingerprint
        )
        completed = {int(n) for n in manifest.get("completed_scenes", [])}
        if manifest.get("status") == PipelineStatus.COMPLETED.value:
            return PipelineResult(
                request.episode_id,
                PipelineStatus.COMPLETED,
                [
                    ScenePipelineResult.from_dict(s)
                    for s in manifest.get("scene_results", [])
                ],
                str(ctx.manifest_path),
                (
                    str(
                        ctx.runtime_directory.parent
                        / "output"
                        / request.episode_id
                        / "manifest.json"
                    )
                    if manifest.get("export")
                    else None
                ),
                [PipelineWarning.from_dict(w) for w in manifest.get("warnings", [])],
                [PipelineErrorInfo.from_dict(e) for e in manifest.get("errors", [])],
                list(manifest.get("completed_stages", [])),
            )
        fresh = self.run_episode_pipeline(request)
        fresh.scene_results = [
            r for r in fresh.scene_results if r.scene_number not in completed
        ] + [
            ScenePipelineResult.from_dict(s) for s in manifest.get("scene_results", [])
        ]
        return fresh

    def validate_pipeline(self) -> bool:
        return self.health_check()["ok"]

    def health_check(self) -> dict[str, Any]:
        return {
            "ok": bool(
                self.storyboard_engine
                and self.director_engine
                and self.scene_composer
                and self.prompt_engine
                and self.audio_engine
            ),
            "dry_run": self.dry_run,
            "mock_mode": self.mock_mode,
        }

    def _stage(
        self, stage: str, manifest: dict[str, Any], ctx: PipelineContext
    ) -> None:
        manifest["status"] = stage
        manifest["updated_at"] = utc_now()
        if stage not in manifest["completed_stages"]:
            manifest["completed_stages"].append(stage)
        self.progress_engine.start_stage(stage, stage.replace("_", " ").title())
        atomic_write_json(ctx.manifest_path, manifest)

    def _memory_context(self, request: EpisodeRequest) -> dict[str, Any]:
        if not self.memory_engine:
            return {}
        out: dict[str, Any] = {}
        for name in (
            "find_similar_topics",
            "find_known_vocabulary",
            "find_learning_progress",
        ):
            method = getattr(self.memory_engine, name, None)
            if callable(method):
                try:
                    out[name] = (
                        method(request.topic)
                        if name == "find_similar_topics"
                        else method()
                    )
                except Exception as exc:
                    out[name] = {"warning": str(exc)}
        return out

    def _plan(
        self, request: EpisodeRequest, memory_context: dict[str, Any]
    ) -> dict[str, Any]:
        if self.planner and hasattr(self.planner, "plan_episode"):
            return self.planner.plan_episode(request, memory_context=memory_context)
        return {"title": request.title, "topic": request.topic, "scenes": []}

    def _storyboard(self, request: EpisodeRequest, plan: Any) -> Any:
        scenes = to_dict(plan).get("scenes") or [
            self.storyboard_engine.create_scene(
                i,
                f"Scene {i}",
                f"Learn {request.topic} part {i}",
                "teach",
                ["Narrator"],
                "classroom",
                "bright classroom",
                "day",
                "clear",
                SceneLearningGoal(
                    "science" if request.topic == "science" else "numbers"
                ),
                SceneEmotion("happy"),
                SceneCamera("medium"),
                dialogues=[
                    SceneDialogue(
                        "Narrator", f"Let's learn {request.topic} number {i}."
                    )
                ],
                timing=SceneTiming(3.0, 2.0, 6.0),
            )
            for i in range(1, request.scene_count + 1)
        ]
        if scenes and isinstance(scenes[0], dict):
            scenes = [self.storyboard_engine.create_scene(**s) for s in scenes]
        return self.storyboard_engine.create_storyboard(
            request.episode_id,
            request.title,
            request.topic,
            request.target_age,
            request.language,
            scenes,
        )

    def _prompt(self, package: Any, request: EpisodeRequest) -> Any:
        context = scene_package_to_prompt_context(package, request)
        try:
            return self.prompt_engine.build(context)
        except Exception as exc:
            if not (self.dry_run or self.mock_mode):
                raise
            LOG.debug("Using mock prompt after prompt engine fallback: %s", exc)

            class MockPrompt:
                full_positive_prompt = (
                    f"educational animation, {context.scene_title}, {context.topic}"
                )
                full_negative_prompt = "low quality, unsafe"

            return MockPrompt()
