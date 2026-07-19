from __future__ import annotations
from pathlib import Path
from typing import Any
from studio.production.exceptions import ValidationError
from studio.production.models import ProductionMode


def validate_request(request: Any, mode: ProductionMode):
    if not getattr(request, "title", ""):
        raise ValidationError(
            "invalid_request", "title is required", stage="validating"
        )
    if not getattr(request, "topic", ""):
        raise ValidationError(
            "invalid_request", "topic is required", stage="validating"
        )
    if int(getattr(request, "scene_count", 0) or 0) <= 0:
        raise ValidationError(
            "invalid_request", "scene_count must be positive", stage="validating"
        )
    if mode == ProductionMode.PRODUCTION and getattr(request, "mock_mode", False):
        raise ValidationError(
            "production_mock_conflict",
            "production mode cannot use mock_mode",
            stage="validating",
        )
    return True


def validate_final_outputs(
    manifest: dict[str, Any], strict: bool = True
) -> dict[str, Any]:
    missing = []
    for k, p in manifest.get("export_outputs", {}).items():
        if p and not Path(p).exists():
            missing.append(k)
    for sid, state in manifest.get("scene_states", {}).items():
        for k, p in state.get("outputs", {}).items():
            if p and not Path(p).exists():
                missing.append(f"{sid}:{k}")
    ok = not missing
    if strict and not ok:
        raise ValidationError(
            "final_validation_failed",
            f"Missing outputs: {missing}",
            stage="finalizing",
            details={"missing": missing},
        )
    return {"ok": ok, "missing": missing, "checked": True}
