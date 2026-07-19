from studio.audio.providers import (
    MockAudioProvider,
    KokoroProvider,
    XTTSProvider,
    PiperProvider,
)
from studio.audio.models import AudioRequest


def test_mock_provider_synthesis(tmp_path):
    p = MockAudioProvider()
    r = p.synthesize(
        AudioRequest("hello world", speaker="kid", emotion="happy"), tmp_path / "a.wav"
    )
    assert r.clip and (tmp_path / "a.wav").exists()


def test_optional_provider_health_does_not_raise():
    for provider in (KokoroProvider(), XTTSProvider(), PiperProvider()):
        assert "ok" in provider.health_check()
