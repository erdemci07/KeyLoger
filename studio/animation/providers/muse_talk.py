from .wav2lip import Wav2LipProvider


class MuseTalkProvider(Wav2LipProvider):
    def provider_name(self):
        return "musetalk"

    def prepare(self, request):
        from studio.animation.exceptions import AnimationDependencyError

        raise AnimationDependencyError("MuseTalk backend is not installed/configured")
