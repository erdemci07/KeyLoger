from __future__ import annotations
from pathlib import Path
import math
import wave
import struct
from ..models import (
    AudioClip,
    AudioRequest,
    AudioResult,
    ProviderCapabilities,
    EMOTIONS,
)
from .base import AudioProvider


class MockAudioProvider(AudioProvider):
    def provider_name(self):
        return "mock"

    def capabilities(self):
        return ProviderCapabilities(
            emotion=True,
            multi_speaker=True,
            speed_control=True,
            pitch_control=True,
            supported_languages=("en", "tr"),
            sample_rates=(16000, 22050, 44100),
        )

    def health_check(self):
        return {"provider": "mock", "ok": True}

    def synthesize(self, request: AudioRequest, output_path):
        warnings = []
        if request.emotion not in EMOTIONS:
            warnings.append(
                f"Unsupported emotion '{request.emotion}', preserving metadata and using neutral tone"
            )
        sr = request.sample_rate
        words = max(1, len(request.text.split()))
        dur = max(0.25, min(12.0, words * 0.28 / max(0.1, request.speed)))
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        freq = 220 + (abs(hash((request.speaker, request.voice))) % 180)
        freq *= max(0.5, min(2.0, request.pitch))
        frames = bytearray()
        for i in range(int(sr * dur)):
            amp = int(
                9000
                * math.sin(2 * math.pi * freq * i / sr)
                * (0.65 + 0.35 * math.sin(2 * math.pi * 3 * i / sr))
            )
            frames.extend(struct.pack("<h", amp))
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(bytes(frames))
        clip = AudioClip(
            path.stem,
            str(path),
            dur,
            sr,
            1,
            "dialogue",
            request.speaker,
            0,
            dur,
            request.metadata,
        )
        return AudioResult(
            request, clip, False, tuple(warnings), "mock", {"synthetic": True}
        )
