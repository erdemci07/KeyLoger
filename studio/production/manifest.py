from __future__ import annotations
import json
import os
import tempfile
import shutil
from pathlib import Path
from typing import Any
from studio.integration.contracts import PIPELINE_VERSION, utc_now
from studio.integration.validation import fingerprint
from studio.production.exceptions import ManifestError

SCHEMA_VERSION = "1.0"
CONTROLLER_VERSION = "1.0"


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def configuration_fingerprint(options: Any) -> str:
    return fingerprint(options.to_dict() if hasattr(options, "to_dict") else options)


def new_manifest(episode_id, request, options, root: Path):
    now = utc_now()
    return {
        "schema_version": SCHEMA_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "episode_id": episode_id,
        "request": request.to_dict() if hasattr(request, "to_dict") else request,
        "options": options.to_dict(),
        "mode": options.mode.value,
        "status": "created",
        "current_stage": "created",
        "previous_stage": None,
        "stage_history": ["created"],
        "created_at": now,
        "updated_at": now,
        "started_at": None,
        "completed_at": None,
        "cancelled_at": None,
        "failed_at": None,
        "scene_states": {},
        "completed_stages": [],
        "warnings": [],
        "failures": [],
        "retry_history": [],
        "provider_selection": {},
        "configuration_fingerprint": configuration_fingerprint(options),
        "memory_saved": False,
        "export_outputs": {},
        "final_validation": {},
        "controller_version": CONTROLLER_VERSION,
        "runtime_directory": str(root),
    }


def load_manifest(path: Path, expected_schema=SCHEMA_VERSION):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ManifestError(
            "manifest_corrupt", f"Unable to load manifest: {exc}"
        ) from exc
    if data.get("schema_version") != expected_schema:
        raise ManifestError(
            "manifest_schema_incompatible",
            f"Unsupported manifest schema {data.get('schema_version')}",
        )
    return data


def backup_manifest(path: Path) -> Path:
    backup = path.with_suffix(path.suffix + f".{utc_now().replace(':','')}.bak")
    shutil.copy2(path, backup)
    return backup
