"""Validation and manifest helpers for StudioPipeline."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any
from .contracts import PIPELINE_VERSION, PipelineStatus, utc_now
from .exceptions import ContractValidationError, ManifestError

STATUSES = {s.value for s in PipelineStatus}


def require_text(value: Any, name: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ContractValidationError(f"{name} is required")
    return text


def require_positive_seconds(value: Any, name: str = "duration_seconds") -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(f"{name} must be a number of seconds") from exc
    if seconds <= 0:
        raise ContractValidationError(f"{name} must be positive")
    return seconds


def scene_id(episode_id: str, scene_number: int) -> str:
    return f"{episode_id}:scene:{int(scene_number):03d}"


def fingerprint(config: dict[str, Any]) -> str:
    blob = json.dumps(_jsonable(config), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def atomic_write_json(path: str | Path, data: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = (
        json.dumps(_jsonable(data), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    fd, tmp = tempfile.mkstemp(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_manifest(
    path: str | Path, expected_episode_id: str, expected_fingerprint: str
) -> dict[str, Any]:
    target = Path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Pipeline manifest is corrupt: {target}") from exc
    except FileNotFoundError as exc:
        raise ManifestError(f"Pipeline manifest does not exist: {target}") from exc
    if data.get("episode_id") != expected_episode_id:
        raise ManifestError("Pipeline manifest episode_id mismatch")
    if data.get("pipeline_version") != PIPELINE_VERSION:
        raise ManifestError("Pipeline manifest version mismatch")
    if data.get("configuration_fingerprint") != expected_fingerprint:
        raise ManifestError("Pipeline manifest configuration mismatch")
    if data.get("status") not in STATUSES:
        raise ManifestError("Pipeline manifest has invalid status")
    return data


def new_manifest(episode_id: str, config_fp: str) -> dict[str, Any]:
    now = utc_now()
    return {
        "episode_id": episode_id,
        "pipeline_version": PIPELINE_VERSION,
        "created_at": now,
        "updated_at": now,
        "status": PipelineStatus.PENDING.value,
        "completed_stages": [],
        "completed_scenes": [],
        "failed_scenes": [],
        "scene_results": [],
        "video_outputs": {},
        "audio_outputs": {},
        "warnings": [],
        "errors": [],
        "configuration_fingerprint": config_fp,
    }


def _jsonable(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return _jsonable(value.to_dict())
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {
            str(k): _jsonable(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "value"):
        return value.value
    return value
