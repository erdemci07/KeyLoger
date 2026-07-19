from studio.audio import AudioRequest, ProviderCapabilities


def test_audio_request_json_round_trip_deterministic():
    req = AudioRequest(text="hello", speaker="A", metadata={"b": 2, "a": 1})
    assert req.to_json() == AudioRequest.from_dict(req.to_dict()).to_json()


def test_capabilities_round_trip():
    caps = ProviderCapabilities(emotion=True, sample_rates=(22050, 44100))
    assert ProviderCapabilities.from_dict(caps.to_dict()).sample_rates == (22050, 44100)
