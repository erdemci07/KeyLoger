from __future__ import annotations
import logging
from threading import RLock
from typing import Callable
from studio.production.models import ProductionEvent

LOG = logging.getLogger(__name__)


class EventDispatcher:
    def __init__(self):
        self._lock = RLock()
        self._callbacks: list[Callable[[ProductionEvent], None]] = []

    def register(self, callback):
        with self._lock:
            self._callbacks.append(callback)
        return callback

    def emit(self, event: ProductionEvent):
        with self._lock:
            callbacks = list(self._callbacks)
        for cb in callbacks:
            try:
                cb(event)
            except Exception:
                LOG.exception("Production event callback failed")
