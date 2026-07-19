"""Audio pipeline exceptions."""


class AudioPipelineError(Exception):
    pass


class AudioProviderError(AudioPipelineError):
    pass


class MissingAudioDependencyError(AudioProviderError):
    pass


class AudioCacheError(AudioPipelineError):
    pass


class AudioTimelineError(AudioPipelineError):
    pass


class AudioMixingError(AudioPipelineError):
    pass
