from studio.animation.timeline import generate_blinks


def test_deterministic_blinks():
    assert [e.to_dict() for e in generate_blinks("s", ("c",), 6, 1)] == [
        e.to_dict() for e in generate_blinks("s", ("c",), 6, 1)
    ]
