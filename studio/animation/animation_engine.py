from __future__ import annotations
from pathlib import Path
from threading import RLock
from typing import Any
import json
import logging
import shutil
from studio.audio.models import SceneAudioPackage
from studio.audio.timeline import AudioTimeline
from .cache import AnimationCache
from .exceptions import AnimationProviderError
from .models import (
    AnimationEvent,
    AnimationFailure,
    AnimationManifest,
    AnimationRequest,
    AnimationResult,
    AnimationSettings,
    AnimationTimeline,
    SceneAnimationPackage,
)
from .providers import AnimationProvider, MockAnimationProvider
from .timeline import (
    atomic_json,
    build_tracks,
    export_timeline,
    fingerprint_timeline,
    generate_blinks,
    resolve_events,
    stable_event_id,
    validate_timeline,
)
from .validator import validate_request

LOG = logging.getLogger(__name__)


def scene_id(episode_id: str, number: int) -> str:
    return f"{episode_id}:scene:{number:03d}"


class AnimationEngine:
    def __init__(
        self,
        output_directory: str | Path = "runtime/animation",
        cache: AnimationCache | None = None,
        default_provider: str = "mock",
        settings: AnimationSettings | None = None,
        providers: list[AnimationProvider] | None = None,
    ):
        self.output_directory = Path(output_directory)
        self.cache = cache or AnimationCache(
            Path(self.output_directory).parent / "animation_cache"
        )
        self.default_provider = default_provider
        self.settings = settings or AnimationSettings()
        self._providers: dict[str, AnimationProvider] = {}
        self._lock = RLock()
        self.register_provider(MockAnimationProvider())
        [self.register_provider(p) for p in providers or []]

    def register_provider(self, provider: AnimationProvider):
        with self._lock:
            self._providers[provider.provider_name()] = provider

    def get_provider(self, name: str) -> AnimationProvider:
        with self._lock:
            if name not in self._providers:
                raise AnimationProviderError(
                    f"Animation provider not registered: {name}"
                )
            return self._providers[name]

    def list_providers(self):
        with self._lock:
            return sorted(self._providers)

    def select_provider(
        self, request: AnimationRequest | None = None, provider_name: str | None = None
    ):
        p = self.get_provider(provider_name or self.default_provider)
        if request and not p.supports_request(request):
            raise AnimationProviderError(
                f"Provider {p.provider_name()} does not support request media formats"
            )
        return p

    def generate_lipsync(
        self,
        scene_package: Any,
        audio_timeline: AudioTimeline | None,
        scene_id_value: str,
        mapping: dict[str, str],
    ) -> list[AnimationEvent]:
        events = []
        if audio_timeline:
            sources = [
                (
                    e.speaker or e.metadata.get("speaker") or e.track_id,
                    float(e.start),
                    float(e.end),
                    e.event_id,
                )
                for e in audio_timeline.ordered_events()
                if e.kind == "dialogue" or e.speaker
            ]
        else:
            sources = [
                (d.speaker, float(d.start), float(d.end), f"dialogue_{i}")
                for i, d in enumerate(getattr(scene_package, "dialogues", ()), 1)
            ]
        for speaker, start, end, eid in sources:
            cid = mapping.get(speaker)
            if not cid:
                continue
            events.append(
                AnimationEvent(
                    stable_event_id(
                        scene_id_value, cid, "lip_sync", start, end, "dialogue"
                    ),
                    scene_id_value,
                    cid,
                    "lip_sync",
                    round(start, 3),
                    round(end, 3),
                    1.0,
                    source="dialogue",
                    metadata={"speaker_id": speaker, "dialogue_event_id": eid},
                )
            )
            events.append(
                AnimationEvent(
                    stable_event_id(
                        scene_id_value,
                        cid,
                        "head_nod",
                        start,
                        min(end, start + 0.35),
                        "speech",
                    ),
                    scene_id_value,
                    cid,
                    "head_nod",
                    round(start, 3),
                    round(min(end, start + 0.35), 3),
                    0.35,
                    source="secondary",
                )
            )
        return events

    def generate_character_animation(
        self, package: Any, sid: str, settings: AnimationSettings
    ) -> list[AnimationEvent]:
        events = []
        duration = float(getattr(package, "estimated_duration", 1))
        chars = tuple(c.character_id for c in getattr(package, "characters", ()))
        if settings.enable_blinking:
            events += generate_blinks(sid, chars, duration, settings.deterministic_seed)
        if settings.enable_breathing:
            for cid in chars:
                events.append(
                    AnimationEvent(
                        stable_event_id(
                            sid, cid, "breathing", 0, duration, "secondary"
                        ),
                        sid,
                        cid,
                        "breathing",
                        0.0,
                        round(duration, 3),
                        0.25,
                        source="secondary",
                    )
                )
        if settings.enable_expressions:
            for d in getattr(package, "dialogues", ()):
                cid = (
                    d.speaker
                    if d.speaker in chars
                    else (chars[0] if chars else d.speaker)
                )
                emotion = {
                    "happy": "smile",
                    "excited": "surprise",
                    "surprised": "surprise",
                    "sad": "sad",
                    "thinking": "thinking",
                }.get(getattr(d, "emotion", "neutral"))
                if emotion:
                    events.append(
                        AnimationEvent(
                            stable_event_id(
                                sid,
                                cid,
                                emotion,
                                float(d.start),
                                float(d.end),
                                "emotion",
                            ),
                            sid,
                            cid,
                            emotion,
                            float(d.start),
                            float(d.end),
                            0.8,
                            source="director_emotion",
                            metadata={"emotion": d.emotion},
                        )
                    )
        if settings.enable_gaze and len(chars) > 1:
            for d in getattr(package, "dialogues", ()):
                for cid in chars:
                    if cid != d.speaker:
                        events.append(
                            AnimationEvent(
                                stable_event_id(
                                    sid,
                                    cid,
                                    "look_at",
                                    float(d.start),
                                    min(float(d.end), float(d.start) + 0.5),
                                    "gaze",
                                ),
                                sid,
                                cid,
                                "look_at",
                                float(d.start),
                                min(float(d.end), float(d.start) + 0.5),
                                0.5,
                                source="secondary",
                                metadata={"target": d.speaker},
                            )
                        )
        if settings.enable_gestures:
            for a in getattr(package, "animation", ()):
                et = {
                    "waving": "wave",
                    "pointing": "point",
                    "smiling": "smile",
                    "talking": "head_nod",
                }.get(getattr(a, "action", ""), None)
                if et:
                    events.append(
                        AnimationEvent(
                            stable_event_id(
                                sid,
                                a.character_id,
                                et,
                                float(a.start),
                                float(a.start + a.duration),
                                "director",
                            ),
                            sid,
                            a.character_id,
                            et,
                            float(a.start),
                            float(a.start + a.duration),
                            float(a.intensity),
                            source="director_gesture",
                        )
                    )
        return events

    def create_animation_timeline(
        self,
        scene_package: Any,
        audio_timeline: AudioTimeline | None = None,
        settings: AnimationSettings | None = None,
    ) -> AnimationTimeline:
        settings = settings or self.settings
        sid = scene_id(scene_package.episode_id, int(scene_package.scene_number))
        chars = tuple(c.character_id for c in getattr(scene_package, "characters", ()))
        speakers = tuple(
            getattr(scene_package.audio, "speaker_order", ())
            or [d.speaker for d in getattr(scene_package, "dialogues", ())]
        )
        mapping = {
            s: (s if s in chars else chars[min(i, len(chars) - 1)] if chars else s)
            for i, s in enumerate(speakers)
        }
        events = self.generate_lipsync(
            scene_package, audio_timeline, sid, mapping
        ) + self.generate_character_animation(scene_package, sid, settings)
        kept, warnings = resolve_events(events, float(scene_package.estimated_duration))
        tl = AnimationTimeline(
            f"{scene_package.episode_id}_{scene_package.scene_number:03d}_animation",
            scene_package.episode_id,
            sid,
            float(scene_package.estimated_duration),
            build_tracks(kept),
            warnings,
            {"speaker_to_character": mapping, "settings": settings.to_dict()},
        )
        validate_timeline(tl)
        return tl

    def animate_scene(
        self,
        scene_package: Any,
        video_output_path: str | Path,
        scene_audio: SceneAudioPackage | AudioTimeline | None = None,
        director_plan: Any | None = None,
        output_path: str | Path | None = None,
        provider_name: str | None = None,
        settings: AnimationSettings | None = None,
        resume: bool = True,
    ) -> SceneAnimationPackage:
        settings = settings or self.settings
        num = int(scene_package.scene_number)
        sid = scene_id(scene_package.episode_id, num)
        root = (
            Path(output_path).parent
            if output_path
            else self.output_directory
            / scene_package.episode_id
            / "scenes"
            / f"scene_{num:03d}"
        )
        root.mkdir(parents=True, exist_ok=True)
        out = Path(output_path) if output_path else root / "animated_scene.mp4"
        tl_path = root / "timeline.json"
        manifest_path = root / "animation_manifest.json"
        if resume and out.exists() and manifest_path.exists():
            return SceneAnimationPackage(
                scene_package.episode_id,
                sid,
                num,
                str(out),
                str(tl_path),
                str(manifest_path),
                json.loads(manifest_path.read_text()).get("provider", "mock"),
                float(scene_package.estimated_duration),
                metadata={"resumed": True},
            )
        audio_tl = None
        audio_path = None
        if isinstance(scene_audio, AudioTimeline):
            audio_tl = scene_audio
        elif scene_audio:
            audio_path = scene_audio.scene_wav_path
            audio_tl = (
                AudioTimeline.load_json(scene_audio.timeline_path)
                if Path(scene_audio.timeline_path).exists()
                else None
            )
        timeline = self.create_animation_timeline(scene_package, audio_tl, settings)
        export_timeline(timeline, tl_path)
        request = AnimationRequest(
            scene_package.episode_id,
            sid,
            num,
            str(video_output_path),
            audio_path,
            str(out),
            float(scene_package.estimated_duration),
            tuple(c.character_id for c in scene_package.characters),
            timeline.metadata.get("speaker_to_character", {}),
            timeline,
            settings,
        )
        validate_request(request)
        provider = self.select_provider(request, provider_name)
        key = self.cache.key(
            {
                "provider": provider.provider_name(),
                "video": self.cache.media_identity(video_output_path),
                "audio": self.cache.media_identity(audio_path),
                "scene_id": sid,
                "timeline": fingerprint_timeline(timeline),
                "settings": settings.to_dict(),
            }
        )
        cached = self.cache.get(key)
        if cached:
            shutil.copyfile(cached, out)
            result = AnimationResult(request, str(out), provider.provider_name(), True)
        else:
            last = None
            for _ in range(settings.provider_retry_count + 1):
                try:
                    provider.prepare(request)
                    result = provider.animate(request)
                    break
                except Exception as exc:
                    last = exc
                    LOG.warning("Animation provider failed: %s", exc)
            else:
                failure = AnimationFailure("provider_failed", str(last), sid, False)
                if settings.strict_lipsync:
                    raise AnimationProviderError(str(last))
                Path(out).write_bytes(Path(video_output_path).read_bytes())
                result = AnimationResult(
                    request, str(out), provider.provider_name(), False, (), (failure,)
                )
            if not Path(result.output_path or "").exists():
                raise AnimationProviderError("Provider did not create output")
            assert result.output_path is not None
            self.cache.put(
                key,
                result.output_path,
                {"scene_id": sid, "timeline": fingerprint_timeline(timeline)},
            )
        manifest = AnimationManifest(
            scene_package.episode_id,
            sid,
            provider.provider_name(),
            str(tl_path),
            str(out),
            "completed",
            result.warnings,
            result.failures,
            {"cache_key": key, "cached": result.cached},
        )
        atomic_json(manifest_path, manifest.to_dict())
        return SceneAnimationPackage(
            scene_package.episode_id,
            sid,
            num,
            str(out),
            str(tl_path),
            str(manifest_path),
            provider.provider_name(),
            float(scene_package.estimated_duration),
            result.warnings,
            result.failures,
            {"cached": result.cached},
        )

    def animate_episode(
        self,
        scenes: list[Any],
        videos: list[str | Path],
        audios: list[Any] | None = None,
    ):
        return [
            self.animate_scene(s, v, (audios or [None] * len(scenes))[i])
            for i, (s, v) in enumerate(zip(scenes, videos))
        ]

    def validate_request(self, r):
        return validate_request(r)

    def validate_timeline(self, t):
        return validate_timeline(t)

    def export_manifest(self, m, path):
        atomic_json(path, m.to_dict())

    def load_manifest(self, path):
        return AnimationManifest.from_dict(json.loads(Path(path).read_text()))

    def resume_scene(self, *a, **k):
        k["resume"] = True
        return self.animate_scene(*a, **k)

    def clear_cache(self):
        self.cache.clear()

    def health_check(self):
        return {n: p.health_check() for n, p in self._providers.items()}
