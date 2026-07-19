from .base import AudioProvider
from ..exceptions import MissingAudioDependencyError
from ..models import ProviderCapabilities


class XTTSProvider(AudioProvider):
    def __init__(self, **config):
        self.config = config

    def _load(self):
        try:
            pass  # type: ignore
        except Exception as exc:
            raise MissingAudioDependencyError(
                "XTTS provider requires optional dependency TTS"
            ) from exc

    def provider_name(self):
        return "xtts"

    def capabilities(self):
        return ProviderCapabilities(
            emotion=True,
            multi_speaker=True,
            voice_cloning=True,
            speed_control=True,
            supported_languages=("en", "tr"),
            sample_rates=(22050, 24000),
        )

    def health_check(self):
        try:
            self._load()
            return {"provider": "xtts", "ok": True}
        except MissingAudioDependencyError as exc:
            return {"provider": "xtts", "ok": False, "error": str(exc)}

    def synthesize(self, request, output_path):
        self._load()
        raise MissingAudioDependencyError(
            "XTTS synthesis adapter is unavailable until TTS runtime is configured"
        )
