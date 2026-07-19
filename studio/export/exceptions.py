class ExportError(Exception):
    """Base export engine error."""


class ExportValidationError(ExportError):
    """Raised when export inputs are incomplete or inconsistent."""
