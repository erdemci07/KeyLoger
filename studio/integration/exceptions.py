"""Integration-layer exceptions for the lightweight StudioPipeline."""

from __future__ import annotations


class PipelineError(Exception):
    """Base exception for integration pipeline failures."""


class ContractValidationError(PipelineError):
    """Raised when an engine payload violates integration contracts."""


class ManifestError(PipelineError):
    """Raised when a resumable manifest is missing, corrupt, or incompatible."""
