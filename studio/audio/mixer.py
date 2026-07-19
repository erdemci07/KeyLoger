from __future__ import annotations
from pathlib import Path

try:
    import audioop  # type: ignore
except ModuleNotFoundError:
    from . import _pcm as audioop
from .models import MixSettings
from .normalizer import AudioNormalizer, read_wav, write_wav
from .timeline import AudioTimeline


class AudioMixer:
    def __init__(self, settings: MixSettings | None = None):
        self.settings = settings or MixSettings()
        self.normalizer = AudioNormalizer()

    def mix_timeline(self, timeline: AudioTimeline, output_path):
        sr = timeline.sample_rate
        ch = timeline.channels
        sw = 2
        total = max(1, int((timeline.end - timeline.start) * sr)) * ch * sw
        mix = bytes(total)
        dialogue_regions = []
        for e in timeline.ordered_events():
            if e.kind == "dialogue":
                dialogue_regions.append((e.start, e.end))
        for e in timeline.ordered_events():
            if not e.clip_path or not Path(e.clip_path).exists():
                continue
            frames, fs, c, s = read_wav(e.clip_path)
            if fs != sr:
                raise ValueError("sample-rate mismatch")
            if c != ch:
                frames = (
                    audioop.tomono(frames, s, 0.5, 0.5)
                    if ch == 1 and c == 2
                    else audioop.tostereo(frames, s, 1, 1)
                )
            gain = e.gain * (
                self.settings.dialogue_gain
                if e.kind in ("dialogue", "narration")
                else (
                    self.settings.music_gain
                    if e.kind == "music"
                    else self.settings.ambience_gain if e.kind == "ambience" else 1.0
                )
            )
            if e.kind in ("music", "ambience") and any(
                not (e.end <= a or e.start >= b) for a, b in dialogue_regions
            ):
                gain *= self.settings.ducking_amount
            frames = audioop.mul(frames, s, gain)
            off = max(0, int(e.start * sr)) * ch * sw
            seg = mix[off : off + len(frames)]
            if len(seg) < len(frames):
                frames = frames[: len(seg)]
            mixed = audioop.add(seg, frames[: len(seg)], sw)
            mix = mix[:off] + mixed + mix[off + len(mixed) :]
        out = Path(output_path)
        write_wav(out, mix, sr, ch, sw)
        if self.settings.normalization.enabled:
            self.normalizer.normalize_file(out, out, self.settings.normalization, ch)
        return out

    def mix_episode(
        self, scene_paths, output_path, sample_rate: int = 22050, channels: int = 1
    ):
        frames = b""
        for p in scene_paths:
            f, sr, ch, sw = read_wav(p)
            if sr != sample_rate:
                raise ValueError("sample-rate mismatch")
            if ch != channels:
                f = (
                    audioop.tomono(f, sw, 0.5, 0.5)
                    if channels == 1
                    else audioop.tostereo(f, sw, 1, 1)
                )
            frames += f
        write_wav(output_path, frames, sample_rate, channels, 2)
        return Path(output_path)
