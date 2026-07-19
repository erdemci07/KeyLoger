from studio.export import EXPORT_PROFILES, get_profile


def test_export_profiles_cover_requested_presets():
    assert {"youtube", "youtube_shorts", "tiktok", "instagram_reels", "archive"} <= set(
        EXPORT_PROFILES
    )
    assert get_profile("YouTube Shorts").resolution == (1080, 1920)
