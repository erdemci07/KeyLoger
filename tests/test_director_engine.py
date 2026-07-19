import json

import pytest

from studio.director_engine import DirectorEngine, DirectorPlan


STORYBOARD = {
    "scenes": [
        {
            "id": "intro",
            "title": "Meet Fractions",
            "characters": ["Narrator", "Mina"],
            "learning_goal": "fractions are equal parts",
            "actions": ["show a sliced apple"],
        },
        {
            "id": "example",
            "title": "Try One Half",
            "dialogue": [{"speaker": "Mina"}, {"speaker": "Narrator"}],
            "summary": "Mina compares two equal apple pieces.",
        },
    ]
}


def test_direct_storyboard_creates_valid_plan():
    plan = DirectorEngine("Educational").direct_storyboard(STORYBOARD)

    assert isinstance(plan, DirectorPlan)
    assert plan.style == "educational"
    assert len(plan.scenes) == 2
    assert plan.total_duration_seconds > 0
    assert plan.scenes[0].speaking_order == ["Narrator", "Mina"]
    assert plan.scenes[1].speaking_order == ["Mina", "Narrator"]
    assert plan.scenes[0].camera.framing != plan.scenes[1].camera.framing


def test_export_json_serializes_plan():
    engine = DirectorEngine("funny")
    plan = engine.direct_storyboard(STORYBOARD)
    payload = json.loads(engine.export_json(plan))

    assert payload["style"] == "funny"
    assert payload["scenes"][0]["animation"]["intensity"] == "bouncy"


def test_unsupported_style_fails():
    with pytest.raises(ValueError, match="Unsupported directing style"):
        DirectorEngine("noir")


def test_empty_storyboard_fails_validation():
    with pytest.raises(ValueError, match="at least one scene"):
        DirectorEngine().direct_storyboard({"scenes": []})
