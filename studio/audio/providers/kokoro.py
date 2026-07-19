from .base import AudioProvider
from ..exceptions import MissingAudioDependencyError
from ..models import ProviderCapabilities


class KokoroProvider(AudioProvider):
    def __init__(self, **config):
        self.config = config
        self._impl = None

    def _load(self):
        try:
            import kokoro  # type: ignore
        except Exception as exc:
            raise MissingAudioDependencyError(
                "Kokoro provider requires optional dependency kokoro"
            ) from exc
        self._impl = kokoro

    def provider_name(self):
        return "kokoro"

    def capabilities(self):
        return ProviderCapabilities(
            emotion=True,
            multi_speaker=True,
            speed_control=True,
            supported_languages=("en",),
            sample_rates=(24000,),
        )

    def health_check(self):
        try:
            self._load()
            return {"provider": "kokoro", "ok": True}
        except MissingAudioDependencyError as exc:
            return {"provider": "kokoro", "ok": False, "error": str(exc)}

    def synthesize(self, request, output_path):
        self._load()
        raise MissingAudioDependencyError(
            "Kokoro synthesis adapter is unavailable until kokoro runtime is configured"
        )
