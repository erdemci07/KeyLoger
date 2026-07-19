from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path
from ..models import AudioRequest, AudioResult, ProviderCapabilities


class AudioProvider(ABC):
    @abstractmethod
    def synthesize(
        self, request: AudioRequest, output_path: str | Path
    ) -> AudioResult: ...
    @abstractmethod
    def health_check(self) -> dict: ...
    @abstractmethod
    def provider_name(self) -> str: ...
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities: ...
