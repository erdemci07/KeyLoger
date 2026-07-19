import pytest
from studio.production.models import ProductionStage
from studio.production.state import ProductionStateMachine
from studio.production import InvalidTransitionError


def test_state_sequence_and_invalid():
    sm = ProductionStateMachine()
    sm.transition(ProductionStage.VALIDATING)
    with pytest.raises(InvalidTransitionError):
        sm.transition(ProductionStage.DIRECTING)
