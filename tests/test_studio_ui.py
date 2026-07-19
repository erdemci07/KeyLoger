from pathlib import Path

from studio.production import ProductionController, ProductionMode
from studio.ui import (
    EXPORT_OPTIONS,
    PAGE_ITEMS,
    PIPELINE_STAGES,
    STYLE_OPTIONS,
    StudioUIV2,
    _json_object,
    prepare_uploaded_image,
    render_progress_page,
    render_shell,
    render_video_creator_intro,
    studio_css,
)
from studio.workflow import WorkflowResult

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


def make_image(tmp_path: Path, name: str = "start.png") -> Path:
    path = tmp_path / name
    path.write_bytes(PNG)
    return path


def _args(tmp_path: Path, **overrides):
    data = {
        "title": "Renkleri Öğreniyoruz",
        "topic": "Minik Fıstık çocuklara ana renkleri anlatır.",
        "image_file": make_image(tmp_path),
        "characters": "Minik Fıstık",
        "environment": "Renkli bahçe",
        "style_preset": "Masal kitabı",
        "movement_description": "Minik Fıstık kameraya el sallasın.",
        "duration": "Kısa test — yaklaşık 5 saniye",
        "export_profile": "YouTube yatay video",
        "quality_preset": "Hızlı Test",
        "advanced_settings": '{"seed": 7}',
    }
    data.update(overrides)
    return list(data.values())


def test_turkish_labels_are_present_in_default_creator():
    html = render_video_creator_intro()
    assert "Yeni Video Oluştur" in html
    assert (
        "Konunu, karakterini ve başlangıç görselini seç. Gerisini MinikFıstık Studio hazırlasın."
        in html
    )
    for step in [
        "Video Bilgileri",
        "Karakter ve Ortam",
        "Görsel ve Hareket",
        "Video Ayarları",
        "Kontrol ve Üretim",
    ]:
        assert step in html


def test_default_primary_page_is_video_creator_not_dashboard():
    shell = render_shell({"health": {}, "mode": "dry_run"}, {}, "Video Oluştur")
    assert "Yeni Video Oluştur" in shell
    assert "Genel Bakış" not in shell
    assert "Dashboard" not in shell


def test_pipeline_stage_cards_are_not_above_creation_form():
    creator = render_video_creator_intro()
    assert "pipeline-timeline" not in creator
    assert "Planlama" not in creator
    assert "Dışa Aktarma" not in creator


def test_progress_page_contains_turkish_pipeline_stages_and_outputs():
    page = render_progress_page(
        {
            "overall_progress": 35,
            "current_stage": "Planlama",
            "current_scene": 1,
            "estimated_remaining_time": "1m 5s",
            "completed_scenes": 1,
            "failed_scenes": 0,
            "queued_scenes": 3,
            "started_at": "2026-01-01",
            "output_path": "runtime/outputs/video.mp4",
        }
    )
    assert "Üretim Durumu" in page
    assert "Üretim başlangıç zamanı" in page
    assert "Oluşan video dosyası" in page
    for _, label in PIPELINE_STAGES:
        assert label in page
    assert "İçerik Hazırlama" in page
    assert "Prompt Hazırlama" not in page


def test_mobile_css_safe_areas_and_touch_inputs():
    css = studio_css()
    assert "padding:8px 8px calc(8px + env(safe-area-inset-bottom))" in css
    assert "bottom:calc(76px + env(safe-area-inset-bottom))" in css
    assert "font-size:16px!important" in css
    assert "min-height:44px" in css
    assert "max-width:100%" in css


def test_beginner_facing_english_labels_removed_from_shell():
    shell = render_shell({"health": {}, "mode": "dry_run"}, {}, "Video Oluştur")
    forbidden = [
        "Dashboard",
        "Episodes",
        "Production",
        "Episode title",
        "Target language",
        "GPU: Ready",
        "Provider: connected",
    ]
    shell_without_required_footer = shell.replace("AI Production Engine • faruk07", "")
    for label in forbidden:
        assert label not in shell_without_required_footer
    assert all(label in shell for _, label in PAGE_ITEMS)


def test_image_upload_validation_and_managed_copy(tmp_path):
    source = make_image(tmp_path, "frame.webp")
    copied = prepare_uploaded_image(source, tmp_path / "runtime" / "inputs")
    assert copied.exists()
    assert copied.suffix == ".webp"


def test_invalid_or_missing_image_errors_are_turkish(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    bad = tmp_path / "bad.txt"
    bad.write_text("not image")
    message = ui.validate_episode(*_args(tmp_path, image_file=bad))
    assert "Başlangıç görseli PNG, JPG, JPEG veya WEBP olmalıdır." in message
    assert "Başlangıç görseli zorunludur." in ui.validate_episode(
        *_args(tmp_path, image_file=None)
    )


def test_beginner_option_labels_map_to_internal_contract_values(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    request = ui.build_episode_request(*_args(tmp_path))
    assert request.language == "tr"
    assert request.metadata["duration_seconds"] == 5
    assert request.metadata["style_preset"] == STYLE_OPTIONS["Masal kitabı"]
    assert request.metadata["export_profile"] == EXPORT_OPTIONS["YouTube yatay video"]
    assert request.metadata["seed"] == 7
    assert Path(request.metadata["input_image_path"]).exists()
    assert "Minik Fıstık" in request.metadata["positive_prompt"]


class FakeWorkflow:
    def __init__(self, output_path: Path):
        self.output_path = output_path
        self.requests = []

    def run(self, request):
        self.requests.append(request)
        self.output_path.write_bytes(b"real mp4")
        return WorkflowResult(self.output_path, {"prompt_id": "p1"})


def test_production_mode_calls_real_workflow_contract(tmp_path):
    workflow = FakeWorkflow(tmp_path / "video.mp4")
    ui = StudioUIV2(
        controller=ProductionController(runtime_directory=tmp_path), workflow=workflow
    )
    episode_id, output = ui.run_episode("production", *_args(tmp_path))
    assert episode_id
    assert workflow.requests
    assert workflow.requests[0].metadata["quality_preset"] == "Hızlı Test"
    assert ui.current_options.mode == ProductionMode.PRODUCTION
    assert "Videon hazır" in output
    assert "Dosya yolu" in output


def test_dry_run_and_mock_modes_remain_supported_without_comfyui(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    dry_id, dry_output = ui.run_episode("dry_run", *_args(tmp_path, title="Deneme"))
    mock_id, mock_output = ui.run_episode("mock", *_args(tmp_path, title="Simülasyon"))
    assert dry_id
    assert mock_id
    assert "Video kimliği" in dry_output
    assert "Video kimliği" in mock_output


def test_advanced_json_is_still_parsed_and_errors_are_turkish():
    assert _json_object('{"quality": "high"}') == {"quality": "high"}
    try:
        _json_object("[]")
    except ValueError as exc:
        assert str(exc) == "Gelişmiş ayarlar geçerli bir JSON nesnesi olmalıdır."
    else:
        raise AssertionError("Expected Turkish JSON validation error")


def test_existing_controller_validation_and_draft_integration(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    assert "Kontrol tamam" in ui.validate_episode(*_args(tmp_path))
    episode_id, message = ui.save_draft(*_args(tmp_path, title="Taslak Video"))
    assert episode_id in ui.controller.list_episodes()
    assert "Taslak kaydedildi" in message
