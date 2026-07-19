import concurrent.futures
import time

import pytest

from studio.prompt_engine import CameraSettings, PromptContext, PromptEngine


def context(style="2D cartoon"):
    return PromptContext(
        episode_id="ep1",
        scene_number=1,
        topic="colors",
        scene_title="Red Apple",
        scene_description="Mina points at a red apple",
        educational_goal="learning colors",
        age_group="preschool children",
        emotion="happy",
        camera=CameraSettings("wide shot", "pan"),
        environment="classroom",
        characters=[{"name": "Mina", "prompt": "Mina with blue dress"}],
        style=style,
        duration=5,
        fps=24,
        language="en",
        animation={"actions": ["pointing", "smiling"]},
        lighting="bright classroom",
    )


def test_loading_fragments():
    engine = PromptEngine()
    assert "low quality" in engine.build_negative(context())


def test_building_positive_prompts_order():
    prompt = PromptEngine().build_positive(context())
    expected = [
        "Mina",
        "classroom",
        "learning colors",
        "happy",
        "pointing",
        "wide shot",
        "bright classroom",
        "2D cartoon",
        "same character",
    ]
    positions = [prompt.index(part) for part in expected]
    assert positions == sorted(positions)


def test_building_negative_prompts():
    prompt = PromptEngine().build_negative(context())
    for term in ["bad anatomy", "watermark", "identity drift"]:
        assert term in prompt


def test_combining_prompts_deduplicates():
    assert PromptEngine().combine("alpha", "alpha", "beta") == "alpha, beta"


def test_validation_rejects_empty_duplicate_and_commas():
    engine = PromptEngine()
    with pytest.raises(ValueError):
        engine.validate("")
    with pytest.raises(ValueError):
        engine.validate("alpha, alpha")
    with pytest.raises(ValueError):
        engine.validate("alpha,, beta")


def test_caching_and_reload(tmp_path):
    root = tmp_path / "prompts"
    (root / "negative").mkdir(parents=True)
    file = root / "negative" / "default.txt"
    file.write_text("first", encoding="utf-8")
    engine = PromptEngine(root)
    assert engine.build_negative(context()) == "first"
    file.write_text("second", encoding="utf-8")
    assert engine.build_negative(context()) == "second"


def test_thread_safety():
    engine = PromptEngine()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda _: engine.build(context()).full_positive_prompt, range(32))
        )
    assert len(set(results)) == 1


def test_style_switching():
    engine = PromptEngine()
    assert "2D cartoon style" in engine.build_style_prompt(context("2D cartoon"))
    assert "watercolor style" in engine.build_style_prompt(context("watercolor"))


def test_cached_generation_under_five_ms_typically():
    engine = PromptEngine()
    engine.build(context())
    start = time.perf_counter()
    engine.build(context())
    assert (time.perf_counter() - start) < 0.005
