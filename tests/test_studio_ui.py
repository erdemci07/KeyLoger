from studio.production import ProductionController, ProductionMode
from studio.ui import (
    ANIMATION_OPTIONS,
    DURATION_OPTIONS,
    EXPORT_OPTIONS,
    PAGE_ITEMS,
    PIPELINE_STAGES,
    STYLE_OPTIONS,
    VOICE_OPTIONS,
    StudioUIV2,
    _json_object,
    render_progress_page,
    render_shell,
    render_video_creator_intro,
    studio_css,
)


def _args(**overrides):
    data = {
        "title": "Renkleri Öğreniyoruz",
        "topic": "Minik Fıstık çocuklara ana renkleri anlatır.",
        "age_range": "4–6 yaş",
        "duration": "Normal video — yaklaşık 1 dakika",
        "language": "Türkçe",
        "characters": "Minik Fıstık",
        "environment": "Renkli bahçe",
        "learning_goals": "Kırmızı, mavi ve sarı renkleri tanısın.",
        "style_preset": "Masal kitabı",
        "voice_preset": "Sıcak anlatıcı",
        "animation_preset": "Yumuşak hareketler",
        "export_profile": "YouTube yatay video",
        "advanced_settings": '{"seed": 7}',
    }
    data.update(overrides)
    return list(data.values())


def test_turkish_labels_are_present_in_default_creator():
    html = render_video_creator_intro()
    assert "Yeni Video Oluştur" in html
    assert (
        "Konunu ve karakterlerini seç, gerisini MinikFıstık Studio hazırlasın." in html
    )
    for step in [
        "Video Bilgileri",
        "Karakter ve Ortam",
        "Ses ve Anlatım",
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


def test_progress_page_contains_turkish_pipeline_stages():
    page = render_progress_page(
        {
            "overall_progress": 35,
            "current_stage": "Planlama",
            "current_scene": 1,
            "estimated_remaining_time": "1m 5s",
            "completed_scenes": 1,
            "failed_scenes": 0,
            "queued_scenes": 3,
        }
    )
    assert "Üretim Durumu" in page
    for _, label in PIPELINE_STAGES:
        assert label in page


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


def test_beginner_option_labels_map_to_internal_contract_values(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    request = ui.build_episode_request(*_args())
    assert request.language == "tr"
    assert (
        request.metadata["duration_minutes"]
        == DURATION_OPTIONS["Normal video — yaklaşık 1 dakika"]
    )
    assert request.metadata["style_preset"] == STYLE_OPTIONS["Masal kitabı"]
    assert request.metadata["voice_preset"] == VOICE_OPTIONS["Sıcak anlatıcı"]
    assert (
        request.metadata["animation_preset"] == ANIMATION_OPTIONS["Yumuşak hareketler"]
    )
    assert request.metadata["export_profile"] == EXPORT_OPTIONS["YouTube yatay video"]
    assert request.metadata["advanced_settings"] == {"seed": 7}


def test_production_mode_still_calls_production_contract(tmp_path):
    class RecordingController(ProductionController):
        def __init__(self):
            super().__init__(runtime_directory=tmp_path)
            self.last_mode = None

        def produce_episode(self, request, options=None):
            self.last_mode = options.mode
            return super().produce_episode(request, options)

    controller = RecordingController()
    ui = StudioUIV2(controller=controller)
    episode_id, output = ui.run_episode(
        "production", *_args(duration="Kısa test — yaklaşık 5 saniye")
    )
    assert episode_id
    assert controller.last_mode == ProductionMode.PRODUCTION
    assert (
        "Videon hazır" in output
        or "Üretim başlatıldı" in output
        or "Video oluşturulamadı" in output
    )


def test_dry_run_and_mock_modes_remain_supported(tmp_path):
    ui = StudioUIV2(controller=ProductionController(runtime_directory=tmp_path))
    dry_id, dry_output = ui.run_episode(
        "dry_run", *_args(title="Deneme", duration="Kısa test — yaklaşık 5 saniye")
    )
    mock_id, mock_output = ui.run_episode(
        "mock", *_args(title="Simülasyon", duration="Kısa test — yaklaşık 5 saniye")
    )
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
    assert "Kontrol tamam" in ui.validate_episode(*_args())
    episode_id, message = ui.save_draft(*_args(title="Taslak Video"))
    assert episode_id in ui.controller.list_episodes()
    assert "Taslak kaydedildi" in message
