from __future__ import annotations
from abc import ABC, abstractmethod
from studio.animation.models import (
    AnimationRequest,
    AnimationResult,
    ProviderCapabilities,
)


class AnimationProvider(ABC):
    @abstractmethod
    def provider_name(self) -> str: ...
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities: ...
    def health_check(self) -> dict:
        return {"provider": self.provider_name(), "ok": True}

    def prepare(self, request: AnimationRequest) -> None:
        return None

    @abstractmethod
    def animate(self, request: AnimationRequest) -> AnimationResult: ...
    def supports_request(self, request: AnimationRequest) -> bool:
        caps = self.capabilities()
        return PathSuffix(
            request.input_video_path
        ) in caps.supported_video_formats and (
            not request.input_audio_path
            or PathSuffix(request.input_audio_path) in caps.supported_audio_formats
        )


def PathSuffix(path: str) -> str:
    return path.rsplit(".", 1)[-1].lower() if "." in path else ""
