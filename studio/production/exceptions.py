"""Structured ProductionController exceptions."""


class ProductionError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        stage: str | None = None,
        recoverable: bool = False,
        details: dict | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.stage = stage
        self.recoverable = recoverable
        self.details = details or {}

    def to_dict(self):
        return {
            "code": self.code,
            "message": self.message,
            "stage": self.stage,
            "recoverable": self.recoverable,
            "details": self.details,
        }


class InvalidTransitionError(ProductionError):
    pass


class ManifestError(ProductionError):
    pass


class ValidationError(ProductionError):
    pass


class CancellationError(ProductionError):
    pass
