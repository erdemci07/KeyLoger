from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import json
import os
import tempfile
from .exceptions import AudioTimelineError
from .models import Serializable


@dataclass(frozen=True)
class TimelineEvent(Serializable):
    event_id: str
    track_id: str
    kind: str
    start: float
    end: float
    clip_path: str | None = None
    speaker: str | None = None
    gain: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(**d)


@dataclass(frozen=True)
class AudioTrack(Serializable):
    track_id: str
    kind: str
    start: float = 0.0
    end: float = 0.0
    events: tuple[TimelineEvent, ...] = ()
    gain: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["track_id"],
            d["kind"],
            float(d.get("start", 0)),
            float(d.get("end", 0)),
            tuple(TimelineEvent.from_dict(x) for x in d.get("events", ())),
            float(d.get("gain", 1)),
            d.get("metadata", {}),
        )


class DialogueTrack(AudioTrack):
    pass


class NarrationTrack(AudioTrack):
    pass


class MusicTrack(AudioTrack):
    pass


class AmbienceTrack(AudioTrack):
    pass


class SoundEffectTrack(AudioTrack):
    pass


@dataclass(frozen=True)
class AudioTimeline(Serializable):
    timeline_id: str
    episode_id: str
    scene_number: int | None
    start: float
    end: float
    sample_rate: int = 22050
    channels: int = 1
    tracks: tuple[AudioTrack, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def ordered_events(self) -> tuple[TimelineEvent, ...]:
        ev = [e for t in self.tracks for e in t.events]
        return tuple(
            sorted(
                ev,
                key=lambda e: (
                    round(e.start, 6),
                    round(e.end, 6),
                    e.track_id,
                    e.kind,
                    e.event_id,
                ),
            )
        )

    def validate(self, allow_overlaps: bool = True) -> bool:
        if self.start < 0 or self.end <= self.start:
            raise AudioTimelineError("Invalid timeline bounds")
        for e in self.ordered_events():
            if e.start < 0 or e.end < e.start:
                raise AudioTimelineError(f"Invalid event timing: {e.event_id}")
            if e.end > self.end + 0.001:
                raise AudioTimelineError(f"Event exceeds timeline: {e.event_id}")
        if not allow_overlaps and self.detect_overlaps():
            raise AudioTimelineError("Timeline contains overlaps")
        return True

    def detect_overlaps(
        self, kinds: tuple[str, ...] | None = None
    ) -> tuple[tuple[TimelineEvent, TimelineEvent], ...]:
        out = []
        ev = [e for e in self.ordered_events() if kinds is None or e.kind in kinds]
        for i, a in enumerate(ev):
            for b in ev[i + 1 :]:
                if b.start >= a.end:
                    break
                if a.track_id == b.track_id and b.start < a.end:
                    out.append((a, b))
        return tuple(out)

    def export_json(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, p)

    @classmethod
    def from_dict(cls, d):
        return cls(
            d["timeline_id"],
            d["episode_id"],
            d.get("scene_number"),
            float(d.get("start", 0)),
            float(d["end"]),
            int(d.get("sample_rate", 22050)),
            int(d.get("channels", 1)),
            tuple(AudioTrack.from_dict(x) for x in d.get("tracks", ())),
            d.get("metadata", {}),
        )

    @classmethod
    def load_json(cls, path: str | Path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
