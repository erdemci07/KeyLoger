from pathlib import Path
import shutil
from studio.animation.models import (
    AnimationRequest,
    AnimationResult,
    ProviderCapabilities,
    AnimationWarning,
)
from .base import AnimationProvider


class MockAnimationProvider(AnimationProvider):
    def provider_name(self):
        return "mock"

    def capabilities(self):
        return ProviderCapabilities(
            lip_sync=True,
            multi_character=True,
            facial_animation=True,
            head_motion=True,
            body_motion=True,
            expression_control=True,
            audio_driven=True,
            batch_processing=True,
            gpu_required=False,
        )

    def animate(self, request: AnimationRequest) -> AnimationResult:
        src = Path(request.input_video_path)
        out = Path(request.output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        if src.resolve() == out.resolve():
            raise ValueError("Animation output must differ from input video")
        if src.exists():
            shutil.copyfile(src, out)
        else:
            out.write_bytes(b"mock animated video")
        return AnimationResult(
            request,
            str(out),
            self.provider_name(),
            False,
            (
                AnimationWarning(
                    "mock_provider",
                    "Mock provider copied input video",
                    request.scene_id,
                ),
            ),
            (),
            {"event_count": len(request.timeline.events()) if request.timeline else 0},
        )
