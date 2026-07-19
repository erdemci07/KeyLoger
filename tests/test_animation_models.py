from studio.animation import AnimationEvent, AnimationTimeline, CharacterAnimationTrack


def test_animation_model_round_trip():
    e = AnimationEvent("e", "s", "c", "lip_sync", 0, 1)
    tl = AnimationTimeline("t", "ep", "s", 2, (CharacterAnimationTrack("c", (e,)),))
    assert AnimationTimeline.from_dict(tl.to_dict()).to_dict() == tl.to_dict()
