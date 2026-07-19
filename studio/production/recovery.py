from __future__ import annotations
from pathlib import Path
from typing import Any


def detect_missing_outputs(manifest: dict[str, Any]) -> list[str]:
    missing = []
    for sid, state in manifest.get("scene_states", {}).items():
        for name, path in state.get("outputs", {}).items():
            if path and not Path(path).exists():
                missing.append(f"{sid}:{name}")
    for name, path in manifest.get("export_outputs", {}).items():
        if path and not Path(path).exists():
            missing.append(f"export:{name}")
    return missing
