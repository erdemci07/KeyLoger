import pytest

from studio.ui import PIPELINE_STAGES, StudioUIV2, render_shell, studio_css
from studio.production import ProductionController


def test_episode_creator_uses_controller_validation(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    message = ui.validate_episode(
        "Counting Stars",
        "numbers",
        "4-6",
        2,
        "en",
        "MinikFistik",
        "space",
        "count to five",
        "storybook",
        "warm_narrator",
        "gentle",
        "youtube",
        "{}",
    )
    assert "Episode is valid" in message


def test_save_draft_creates_manifest_through_production_controller(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    episode_id, message = ui.save_draft(
        "Forest Letters",
        "alphabet",
        "4-6",
        1,
        "en",
        "MinikFistik, BulutDede",
        "forest",
        "learn A and B",
        "2d_cartoon",
        "child_friendly",
        "expressive",
        "archive",
        '{"seed": 7}',
    )
    assert episode_id in ui.controller.list_episodes()
    assert "Draft saved" in message
    manifest = ui.controller.get_manifest(episode_id)
    assert manifest["request"]["metadata"]["advanced_settings"] == {"seed": 7}


def test_shell_renders_navigation_footer_and_progress():
    html = render_shell(
        {
            "episodes": [],
            "completed_today": 1,
            "failed_today": 0,
            "health": {"ok": True},
        },
        {"overall_progress": 42, "current_stage": "planning", "queued_scenes": 3},
        "Production",
    )
    assert "AI Production Engine • faruk07" in html
    assert 'aria-label="Open Production"' in html
    assert "Pipeline stage video" in html
    assert all(stage in html for stage in PIPELINE_STAGES)


def test_css_contains_responsive_and_theme_rules():
    css = studio_css()
    assert "prefers-color-scheme:light" in css
    assert "max-width:1050px" in css
    assert "max-width:720px" in css
    assert ".brand-signature" in css


def test_invalid_advanced_settings_reports_clear_error(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    with pytest.raises(ValueError, match="JSON object"):
        ui.build_episode_request(
            "T", "topic", "4-6", 1, "en", "c", "e", "g", "s", "v", "a", "x", "[]"
        )
