from pathlib import Path
from .exceptions import AnimationValidationError
from .models import AnimationRequest
from .timeline import validate_timeline


def validate_request(request: AnimationRequest) -> bool:
    if request.scene_duration_seconds <= 0:
        raise AnimationValidationError("Scene duration must be positive")
    if not Path(request.input_video_path).exists():
        raise AnimationValidationError(
            f"Video does not exist: {request.input_video_path}"
        )
    if request.input_audio_path and not Path(request.input_audio_path).exists():
        raise AnimationValidationError(
            f"Audio does not exist: {request.input_audio_path}"
        )
    if Path(request.input_video_path).resolve() == Path(request.output_path).resolve():
        raise AnimationValidationError("Output path must differ from input video path")
    if request.timeline:
        validate_timeline(request.timeline)
    missing = set(request.speaker_to_character.values()) - set(request.character_ids)
    if missing:
        raise AnimationValidationError(
            f"Requested character missing from ScenePackage: {sorted(missing)}"
        )
    return True
