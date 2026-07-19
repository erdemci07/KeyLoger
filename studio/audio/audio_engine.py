from __future__ import annotations
from dataclasses import asdict, is_dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Sequence
import json
import os
import re
import tempfile
from .cache import AudioCache
from .exceptions import AudioProviderError
from .mixer import AudioMixer
from .models import (
    AudioClip,
    AudioRequest,
    AudioResult,
    EpisodeAudioPackage,
    MixSettings,
    SceneAudioPackage,
)
from .timeline import AudioTimeline, AudioTrack, TimelineEvent
from .providers.base import AudioProvider
from .providers.mock_provider import MockAudioProvider


def _safe(s):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s)).strip("_") or "item"


def _atomic_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(txt)
    os.replace(tmp, p)


def _objdict(o):
    return asdict(o) if is_dataclass(o) else dict(getattr(o, "__dict__", o or {}))


class AudioEngine:
    def __init__(
        self,
        config: Any = None,
        output_directory: str | Path = "runtime/audio",
        cache_directory: str | Path = "runtime/audio_cache",
        default_provider: str = "mock",
        sample_rate: int = 22050,
        channels: int = 1,
        retry_count: int = 1,
        mix_settings: MixSettings | None = None,
    ):
        self._lock = RLock()
        self.providers = {}
        self.selected_provider = default_provider
        self.sample_rate = getattr(config, "audio_sample_rate", sample_rate)
        self.channels = getattr(config, "audio_channels", channels)
        self.output_directory = Path(
            getattr(config, "audio_output_directory", output_directory)
        )
        self.cache = AudioCache(
            getattr(config, "audio_cache_directory", cache_directory)
        )
        self.retry_count = getattr(config, "audio_provider_retry_count", retry_count)
        self.mix_settings = mix_settings or MixSettings(
            sample_rate=self.sample_rate, channels=self.channels
        )
        self.mixer = AudioMixer(self.mix_settings)
        self.voice_map = {}
        self.register_provider(MockAudioProvider())

    def register_provider(self, p: AudioProvider):
        with self._lock:
            self.providers[p.provider_name()] = p

    def get_provider(self, name=None):
        with self._lock:
            n = name or self.selected_provider
            if n not in self.providers:
                raise KeyError(f"Audio provider not registered: {n}")
            return self.providers[n]

    def list_providers(self):
        with self._lock:
            return tuple(sorted(self.providers))

    def select_provider(self, name):
        self.get_provider(name)
        self.selected_provider = name

    def health_check(self):
        return {n: p.health_check() for n, p in list(self.providers.items())}

    def clear_cache(self, key=None):
        self.cache.clear(key)

    def _voice_for(self, speaker, explicit=None):
        if explicit:
            return explicit
        with self._lock:
            return self.voice_map.setdefault(
                speaker, f"voice_{len(self.voice_map)+1:03d}"
            )

    def generate_dialogue(
        self, request: AudioRequest, output_path=None, provider_name=None
    ):
        return self._generate(request, output_path, provider_name)

    def generate_narration(self, text, **kw):
        return self._generate(
            AudioRequest(text=text, speaker="narrator", **kw), kw.get("output_path")
        )

    def _generate(self, request, output_path=None, provider_name=None):
        provider = self.get_provider(provider_name)
        caps = provider.capabilities()
        warns = []
        if request.emotion != "neutral" and not caps.emotion:
            warns.append(
                "Provider does not support emotion; using neutral synthesis while preserving metadata"
            )
        if request.speed != 1.0 and not caps.speed_control:
            warns.append("Provider does not support speed control; preserving metadata")
        if request.pitch != 1.0 and not caps.pitch_control:
            warns.append("Provider does not support pitch control; preserving metadata")
        key = self.cache.key_for(provider.provider_name(), request)
        cached = self.cache.get(key)
        if cached and cached.clip:
            return AudioResult(
                request,
                cached.clip,
                True,
                tuple(warns) + cached.warnings,
                provider.provider_name(),
                cached.metadata,
            )
        out = Path(output_path or self.cache.paths(key)[2])
        last = None
        for _ in range(max(1, self.retry_count)):
            try:
                res = provider.synthesize(request, out)
                res = AudioResult(
                    request,
                    res.clip,
                    False,
                    tuple(warns) + res.warnings,
                    provider.provider_name(),
                    res.metadata,
                )
                return self.cache.put(key, res, out)
            except Exception as exc:
                last = exc
        raise AudioProviderError(
            f"Audio synthesis failed for {request.speaker}: {last}"
        ) from last

    def generate_scene_audio(self, scene, resume=True):
        episode_id = str(getattr(scene, "episode_id", "episode"))
        num = int(getattr(scene, "scene_number", 1))
        duration = float(
            getattr(
                scene,
                "estimated_duration",
                getattr(getattr(scene, "render", None), "duration", 1.0),
            )
        )
        root = self.output_directory / _safe(episode_id) / "scenes" / f"scene_{num:03d}"
        scene_wav = root / "scene.wav"
        timeline_path = root / "timeline.json"
        if resume and scene_wav.exists() and timeline_path.exists():
            return SceneAudioPackage(
                episode_id,
                num,
                str(timeline_path),
                str(scene_wav),
                (),
                ("resumed completed scene audio",),
                (),
                duration,
            )
        dialogues = tuple(getattr(scene, "dialogues", ()))
        audio = getattr(scene, "audio", None)
        tracks = []
        events = []
        clips = []
        warnings = []
        for i, d in enumerate(sorted(dialogues, key=lambda x: getattr(x, "order", 0))):
            speaker = str(getattr(d, "speaker", "narrator"))
            start = max(0, float(getattr(d, "start", 0)))
            end = float(getattr(d, "end", start + 1))
            req = AudioRequest(
                str(getattr(d, "text", "")),
                speaker,
                self._voice_for(speaker),
                str(getattr(d, "emotion", "neutral")),
                sample_rate=self.sample_rate,
                metadata={"scene_number": num, "order": i},
            )
            res = self.generate_dialogue(
                req, root / "dialogue" / f"{i+1:03d}_{_safe(speaker)}.wav"
            )
            warnings += list(res.warnings)
            if not res.clip:
                raise AudioProviderError(
                    "Mandatory dialogue generation produced no clip"
                )
            clip = AudioClip(
                res.clip.clip_id,
                res.clip.path,
                res.clip.duration,
                res.clip.sample_rate,
                res.clip.channels,
                "dialogue",
                speaker,
                start,
                min(end, start + res.clip.duration),
                res.clip.metadata,
            )
            clips.append(clip)
            events.append(
                TimelineEvent(
                    f"dialogue_{i+1:03d}",
                    "dialogue",
                    "dialogue",
                    start,
                    clip.end,
                    clip.path,
                    speaker,
                    metadata={"emotion": req.emotion, "voice": req.voice},
                )
            )
            if i > 0:
                events.append(
                    TimelineEvent(
                        f"pause_{i:03d}",
                        "dialogue",
                        "pause",
                        max(0, events[-2].end),
                        start,
                        metadata={"speaker": speaker},
                    )
                )
        tracks.append(AudioTrack("dialogue", "dialogue", 0, duration, tuple(events)))
        for kind, attr in [
            ("ambience", "background_ambience"),
            ("music", "music_layer"),
        ]:
            name = getattr(audio, attr, None) if audio else None
            if name:
                asset = self._find_asset(kind, name)
                if asset:
                    tracks.append(
                        AudioTrack(
                            kind,
                            kind,
                            0,
                            duration,
                            (TimelineEvent(kind, kind, kind, 0, duration, str(asset)),),
                        )
                    )
                else:
                    warnings.append(f"{kind} asset unavailable: {name}")
        timeline = AudioTimeline(
            f"{episode_id}_{num:03d}",
            episode_id,
            num,
            0,
            duration,
            self.sample_rate,
            self.channels,
            tuple(tracks),
            {"scene_duration": duration},
        )
        timeline.validate(True)
        timeline.export_json(timeline_path)
        self.mixer.mix_timeline(timeline, scene_wav)
        return SceneAudioPackage(
            episode_id,
            num,
            str(timeline_path),
            str(scene_wav),
            tuple(clips),
            tuple(warnings),
            (),
            duration,
        )

    def _find_asset(self, kind, name):
        p = Path(str(name))
        if p.exists():
            return p
        for root in (Path("assets") / "audio" / kind, Path("assets") / "audio"):
            for ext in (".wav", ".wave"):
                q = root / f"{_safe(name)}{ext}"
                if q.exists():
                    return q
        return None

    def generate_episode_audio(
        self, scenes: Sequence[Any], episode_id: str | None = None
    ):
        packages = []
        warnings = []
        errors = []
        for s in scenes:
            try:
                packages.append(self.generate_scene_audio(s))
                warnings += list(packages[-1].warnings)
            except Exception as exc:
                errors.append(str(exc))
        eid = episode_id or (packages[0].episode_id if packages else "episode")
        root = self.output_directory / _safe(eid)
        ep = root / "episode.wav"
        tl = root / "episode_timeline.json"
        manifest = root / "manifest.json"
        if packages:
            self.mixer.mix_episode(
                [p.scene_wav_path for p in packages],
                ep,
                self.sample_rate,
                self.channels,
            )
        offset = 0
        ev = []
        for p in packages:
            ev.append(
                TimelineEvent(
                    f"scene_{p.scene_number:03d}",
                    "episode",
                    "scene",
                    offset,
                    offset + p.duration,
                    p.scene_wav_path,
                )
            )
            offset += p.duration
        timeline = AudioTimeline(
            f"{eid}_episode",
            eid,
            None,
            0,
            offset,
            self.sample_rate,
            self.channels,
            (AudioTrack("episode", "episode", 0, offset, tuple(ev)),),
            {},
        )
        timeline.export_json(tl)
        pkg = EpisodeAudioPackage(
            eid,
            str(ep),
            str(tl),
            str(manifest),
            tuple(packages),
            tuple(warnings),
            tuple(errors),
            offset,
        )
        _atomic_json(manifest, pkg.to_dict())
        return pkg

    def generate_music_layer(self, category):
        return self._find_asset("music", category)

    def generate_ambience_layer(self, category):
        return self._find_asset("ambience", category)

    def export_timeline(self, timeline, path):
        timeline.export_json(path)

    def load_timeline(self, path):
        return AudioTimeline.load_json(path)
