from studio.animation.models import ProviderCapabilities
from studio.animation.exceptions import AnimationDependencyError
from .mock_provider import MockAnimationProvider


class Wav2LipProvider(MockAnimationProvider):
    def __init__(self, executable_path=None, model_path=None, options=None):
        self.executable_path = executable_path
        self.model_path = model_path
        self.options = options or {}

    def provider_name(self):
        return "wav2lip"

    def capabilities(self):
        return ProviderCapabilities(
            lip_sync=True,
            audio_driven=True,
            gpu_required=True,
            supported_video_formats=("mp4", "mov"),
            supported_audio_formats=("wav", "mp3"),
        )

    def prepare(self, request):
        raise AnimationDependencyError("Wav2Lip backend is not installed/configured")

    def animate(self, request):
        self.prepare(request)
