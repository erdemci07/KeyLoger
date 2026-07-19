from __future__ import annotations
from studio.production.exceptions import InvalidTransitionError
from studio.production.models import ProductionStage

ACTIVE = [
    ProductionStage.VALIDATING,
    ProductionStage.LOADING_MEMORY,
    ProductionStage.PLANNING,
    ProductionStage.STORYBOARDING,
    ProductionStage.DIRECTING,
    ProductionStage.COMPOSING,
    ProductionStage.PROMPTING,
    ProductionStage.QUEUEING,
    ProductionStage.RENDERING_VIDEO,
    ProductionStage.GENERATING_AUDIO,
    ProductionStage.ANIMATING,
    ProductionStage.MERGING,
    ProductionStage.EXPORTING,
    ProductionStage.FINALIZING,
]
SEQUENCE = [ProductionStage.CREATED, *ACTIVE, ProductionStage.COMPLETED]


class ProductionStateMachine:
    def __init__(
        self,
        stage: ProductionStage = ProductionStage.CREATED,
        previous: ProductionStage | None = None,
    ):
        self.current = ProductionStage(stage)
        self.previous = previous
        self.history = [self.current.value]

    def can_transition(self, target: ProductionStage) -> bool:
        target = ProductionStage(target)
        if self.current == ProductionStage.COMPLETED:
            return target == ProductionStage.COMPLETED
        if target in {
            ProductionStage.PAUSED,
            ProductionStage.CANCELLED,
            ProductionStage.FAILED,
        }:
            return self.current != ProductionStage.COMPLETED
        if self.current == ProductionStage.PAUSED:
            return target == self.previous
        try:
            return SEQUENCE.index(target) == SEQUENCE.index(self.current) + 1
        except ValueError:
            return False

    def transition(self, target: ProductionStage):
        target = ProductionStage(target)
        if not self.can_transition(target):
            raise InvalidTransitionError(
                "invalid_transition",
                f"Invalid production transition {self.current.value} -> {target.value}",
                stage=self.current.value,
            )
        if target == ProductionStage.PAUSED:
            self.previous = self.current
        elif self.current != ProductionStage.PAUSED:
            self.previous = self.current
        self.current = target
        self.history.append(target.value)
        return self.current
