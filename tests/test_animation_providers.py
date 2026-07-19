import pytest
from studio.animation import (
    MockAnimationProvider,
    Wav2LipProvider,
    AnimationDependencyError,
)


def test_real_provider_lazy_failure():
    with pytest.raises(AnimationDependencyError):
        Wav2LipProvider().prepare(None)


def test_mock_caps():
    assert MockAnimationProvider().capabilities().lip_sync
