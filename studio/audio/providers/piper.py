from .base import AudioProvider
from ..exceptions import MissingAudioDependencyError
from ..models import ProviderCapabilities


class PiperProvider(AudioProvider):
    def __init__(self, **config):
        self.config = config

    def _load(self):
        try:
            pass  # type: ignore
        except Exception as exc:
            raise MissingAudioDependencyError(
                "Piper provider requires optional dependency piper"
            ) from exc

    def provider_name(self):
        return "piper"

    def capabilities(self):
        return ProviderCapabilities(
            speed_control=True, supported_languages=("en",), sample_rates=(22050,)
        )

    def health_check(self):
        try:
            self._load()
            return {"provider": "piper", "ok": True}
        except MissingAudioDependencyError as exc:
            return {"provider": "piper", "ok": False, "error": str(exc)}

    def synthesize(self, request, output_path):
        self._load()
        raise MissingAudioDependencyError(
            "Piper synthesis adapter is unavailable until piper runtime is configured"
        )
