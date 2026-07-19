from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class ExportProfile:
    name: str
    resolution: tuple[int, int]
    fps: int
    codec: str = "h264"
    include_thumbnail: bool = True
    include_metadata: bool = True
    include_subtitles: bool = True
    aspect: str = "16:9"


EXPORT_PROFILES: dict[str, ExportProfile] = {
    "youtube": ExportProfile("youtube", (1920, 1080), 24),
    "youtube_shorts": ExportProfile("youtube_shorts", (1080, 1920), 30, aspect="9:16"),
    "tiktok": ExportProfile("tiktok", (1080, 1920), 30, aspect="9:16"),
    "instagram_reels": ExportProfile(
        "instagram_reels", (1080, 1920), 30, aspect="9:16"
    ),
    "archive": ExportProfile("archive", (1920, 1080), 24, "h264", True, True, True),
}


def get_profile(name: str | ExportProfile) -> ExportProfile:
    if isinstance(name, ExportProfile):
        return name
    key = name.lower().replace("-", "_").replace(" ", "_")
    if key not in EXPORT_PROFILES:
        raise ValueError(f"Unknown export profile: {name}")
    return EXPORT_PROFILES[key]
