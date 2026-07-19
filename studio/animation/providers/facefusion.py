from .wav2lip import Wav2LipProvider


class FaceFusionProvider(Wav2LipProvider):
    def provider_name(self):
        return "facefusion"

    def prepare(self, request):
        from studio.animation.exceptions import AnimationDependencyError

        raise AnimationDependencyError("FaceFusion backend is not installed/configured")
