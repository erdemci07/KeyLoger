from studio.integration.contracts import EpisodeRequest
from studio.production import ProductionMode, ProductionOptions, ProductionRequest


def test_deterministic_serialization():
    req = ProductionRequest(
        EpisodeRequest("e1", "T", "topic"), ProductionOptions(mode=ProductionMode.MOCK)
    )
    assert ProductionRequest.from_dict(req.to_dict()).to_dict() == req.to_dict()
