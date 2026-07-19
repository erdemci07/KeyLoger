from __future__ import annotations
from dataclasses import dataclass
from threading import Event, RLock
from studio.integration.contracts import utc_now


@dataclass
class CancellationState:
    requested: bool = False
    reason: str | None = None
    requested_at: str | None = None
    cancelled_at: str | None = None

    def to_dict(self):
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


class CancellationToken:
    def __init__(self):
        self._event = Event()
        self._lock = RLock()
        self.state = CancellationState()

    def cancel(self, reason="user_requested"):
        with self._lock:
            self.state.requested = True
            self.state.reason = reason
            self.state.requested_at = self.state.requested_at or utc_now()
            self._event.set()

    def throw_if_cancelled(self):
        if self._event.is_set():
            from studio.production.exceptions import CancellationError

            raise CancellationError(
                "cancelled", self.state.reason or "cancelled", recoverable=False
            )

    @property
    def is_cancelled(self):
        return self._event.is_set()
