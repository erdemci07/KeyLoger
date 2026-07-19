from __future__ import annotations
from collections import defaultdict
from pathlib import Path
from typing import Any
import hashlib
import json
import os
import random
import tempfile
from .exceptions import AnimationTimelineError
from .models import (
    AnimationEvent,
    AnimationTimeline,
    AnimationWarning,
    CharacterAnimationTrack,
)


def stable_event_id(
    scene_id: str,
    character_id: str,
    event_type: str,
    start: float,
    end: float,
    source: str,
) -> str:
    raw = f"{scene_id}|{character_id}|{event_type}|{start:.3f}|{end:.3f}|{source}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def atomic_json(path: str | Path, data: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, p)


def load_timeline(path: str | Path) -> AnimationTimeline:
    return AnimationTimeline.from_dict(
        json.loads(Path(path).read_text(encoding="utf-8"))
    )


def export_timeline(tl: AnimationTimeline, path: str | Path) -> None:
    atomic_json(path, tl.to_dict())


def validate_timeline(tl: AnimationTimeline) -> bool:
    if tl.duration_seconds <= 0:
        raise AnimationTimelineError("Scene duration must be positive")
    for e in tl.events():
        if e.start_time_seconds < 0 or e.end_time_seconds < e.start_time_seconds:
            raise AnimationTimelineError(f"Invalid timing: {e.event_id}")
        if e.end_time_seconds > tl.duration_seconds + 0.001:
            raise AnimationTimelineError(f"Event exceeds scene duration: {e.event_id}")
    return True


def detect_conflicts(
    events: tuple[AnimationEvent, ...],
) -> tuple[tuple[AnimationEvent, AnimationEvent], ...]:
    incompatible = {
        ("blink", "surprise"),
        ("blink", "sad"),
        ("blink", "thinking"),
        ("idle_motion", "wave"),
        ("idle_motion", "point"),
        ("mouth_open", "lip_sync"),
        ("mouth_close", "lip_sync"),
    }
    out = []
    ev = sorted(
        events, key=lambda e: (e.character_id, e.start_time_seconds, e.end_time_seconds)
    )
    for i, a in enumerate(ev):
        for b in ev[i + 1 :]:
            if a.character_id != b.character_id:
                continue
            if b.start_time_seconds >= a.end_time_seconds:
                break
            if (a.event_type, b.event_type) in incompatible or (
                b.event_type,
                a.event_type,
            ) in incompatible:
                out.append((a, b))
    return tuple(out)


def resolve_events(
    events: list[AnimationEvent], duration: float
) -> tuple[tuple[AnimationEvent, ...], tuple[AnimationWarning, ...]]:
    warnings: list[AnimationWarning] = []
    kept: list[AnimationEvent] = []
    for e in sorted(
        events, key=lambda x: (x.start_time_seconds, -int(x.priority or 0), x.event_id)
    ):
        if e.start_time_seconds > duration:
            warnings.append(
                AnimationWarning(
                    "event_discarded",
                    "Event starts after scene duration",
                    e.scene_id,
                    {"event_id": e.event_id},
                )
            )
            continue
        if e.end_time_seconds > duration:
            e = AnimationEvent(
                e.event_id,
                e.scene_id,
                e.character_id,
                e.event_type,
                e.start_time_seconds,
                duration,
                e.intensity,
                e.priority,
                e.source,
                e.metadata,
            )
            warnings.append(
                AnimationWarning(
                    "event_trimmed",
                    "Event trimmed to scene duration",
                    e.scene_id,
                    {"event_id": e.event_id},
                )
            )
        conflict = False
        for old in kept:
            if (
                old.character_id == e.character_id
                and e.start_time_seconds < old.end_time_seconds
                and old.start_time_seconds < e.end_time_seconds
            ):
                pair = {old.event_type, e.event_type}
                if pair in (
                    {"lip_sync", "mouth_open"},
                    {"lip_sync", "mouth_close"},
                    {"idle_motion", "wave"},
                    {"idle_motion", "point"},
                    {"blink", "surprise"},
                    {"blink", "sad"},
                    {"blink", "thinking"},
                ):
                    if (old.priority or 0) >= (e.priority or 0):
                        conflict = True
                        warnings.append(
                            AnimationWarning(
                                "event_suppressed",
                                "Lower priority incompatible event suppressed",
                                e.scene_id,
                                {"event_id": e.event_id, "kept": old.event_id},
                            )
                        )
                        break
        if not conflict:
            kept.append(e)
    return tuple(
        sorted(
            kept,
            key=lambda e: (e.start_time_seconds, -int(e.priority or 0), e.event_id),
        )
    ), tuple(warnings)


def build_tracks(
    events: tuple[AnimationEvent, ...],
) -> tuple[CharacterAnimationTrack, ...]:
    m = defaultdict(list)
    for e in events:
        m[e.character_id].append(e)
    return tuple(CharacterAnimationTrack(k, tuple(v)) for k, v in sorted(m.items()))


def generate_blinks(
    scene_id: str, character_ids: tuple[str, ...], duration: float, seed: int
) -> list[AnimationEvent]:
    out = []
    for cid in character_ids:
        rng = random.Random(f"{seed}:{scene_id}:{cid}:blink")
        t = 1.0 + rng.random() * 1.2
        while t < duration:
            out.append(
                AnimationEvent(
                    stable_event_id(scene_id, cid, "blink", t, t + 0.12, "secondary"),
                    scene_id,
                    cid,
                    "blink",
                    round(t, 3),
                    round(min(duration, t + 0.12), 3),
                    0.5,
                    source="secondary",
                )
            )
            t += 2.4 + rng.random() * 1.8
    return out


def fingerprint_timeline(tl: AnimationTimeline) -> str:
    return hashlib.sha256(tl.to_json().encode()).hexdigest()
