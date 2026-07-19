"""Animation engine exceptions."""


class AnimationError(Exception):
    pass


class AnimationValidationError(AnimationError):
    pass


class AnimationProviderError(AnimationError):
    pass


class AnimationDependencyError(AnimationProviderError):
    pass


class AnimationCacheError(AnimationError):
    pass


class AnimationTimelineError(AnimationError):
    pass
