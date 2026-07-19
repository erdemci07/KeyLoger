from .wav2lip import Wav2LipProvider


class LivePortraitProvider(Wav2LipProvider):
    def provider_name(self):
        return "liveportrait"

    def prepare(self, request):
        from studio.animation.exceptions import AnimationDependencyError

        raise AnimationDependencyError(
            "LivePortrait backend is not installed/configured"
        )
