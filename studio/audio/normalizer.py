from __future__ import annotations
from pathlib import Path

try:
    import audioop  # type: ignore
except ModuleNotFoundError:
    from . import _pcm as audioop
import wave
from .models import NormalizationSettings


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        return (
            w.readframes(w.getnframes()),
            w.getframerate(),
            w.getnchannels(),
            w.getsampwidth(),
        )


def write_wav(path, frames, sample_rate, channels=1, sampwidth=2):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(sampwidth)
        w.setframerate(sample_rate)
        w.writeframes(frames)


def duration(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


class AudioNormalizer:
    def normalize_file(
        self,
        input_path,
        output_path=None,
        settings=NormalizationSettings(),
        channels: int | None = None,
    ):
        frames, sr, ch, sw = read_wav(input_path)
        if channels and channels != ch:
            frames = (
                audioop.tomono(frames, sw, 0.5, 0.5)
                if channels == 1 and ch == 2
                else audioop.tostereo(frames, sw, 1, 1)
            )
            ch = channels
        if settings.trim_silence:
            frames = self.trim_silence_frames(frames, sw)
        frames = (
            audioop.bias(frames, sw, -int(audioop.avg(frames, sw)))
            if frames
            else frames
        )
        peak = audioop.max(frames, sw) if frames else 0
        if settings.enabled and peak > 0:
            maxv = float((1 << (8 * sw - 1)) - 1)
            factor = min(settings.peak_target * maxv / peak, 32.0)
            frames = audioop.mul(frames, sw, factor)
        out = Path(output_path or input_path)
        write_wav(out, frames, sr, ch, sw)
        return out

    def trim_silence_frames(
        self, frames: bytes, sw: int, threshold: int = 128, chunk: int = 1024
    ) -> bytes:
        if not frames:
            return frames
        start = 0
        end = len(frames)
        while (
            start + sw <= end
            and audioop.max(frames[start : start + sw], sw) <= threshold
        ):
            start += sw
        while (
            end - sw >= start and audioop.max(frames[end - sw : end], sw) <= threshold
        ):
            end -= sw
        return frames[start:end]
