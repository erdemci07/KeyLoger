from studio.animation.timeline import resolve_events
from studio.animation import AnimationEvent


def test_priority_suppresses_blink():
    e1 = AnimationEvent("a", "s", "c", "surprise", 0, 1)
    e2 = AnimationEvent("b", "s", "c", "blink", 0.2, 0.3)
    kept, w = resolve_events([e2, e1], 2)
    assert [e.event_type for e in kept] == ["surprise"] and w
