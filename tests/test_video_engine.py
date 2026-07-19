from pathlib import Path

import pytest

from studio.video_engine import (
    RenderJob,
    TransientRenderError,
    VideoEngine,
    VideoValidationConfig,
)


class Workflow:
    def prepare_workflow(self, template, job):
        return dict(template or {})

    def apply_prompts(self, workflow, prompt, negative_prompt):
        workflow["applied_prompt"] = prompt
        workflow["applied_negative_prompt"] = negative_prompt
        return workflow

    def enable_four_step_mode(self, workflow):
        workflow["four_step_mode"] = True
        workflow["steps"] = 4
        return workflow


class Queue:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.submitted = []

    def submit(self, workflow):
        self.submitted.append(workflow)
        return len(self.submitted) - 1

    def status(self, submission):
        output = self.outputs[submission]
        return {
            "status": "completed",
            "output_path": str(output),
            "vram_usage_mb": 1234,
            "fps": 8,
        }


class Progress:
    def __init__(self):
        self.events = []

    def notify(self, event, job, payload):
        self.events.append((event, payload))


class Assets:
    def __init__(self, metadata):
        self.metadata = metadata
        self.saved = []

    def probe_video(self, path):
        return self.metadata[path]

    def save_output(self, path, job, asset_type):
        self.saved.append((path, asset_type))
        destination = Path(job.output_dir) / path.name
        destination.write_bytes(path.read_bytes())
        return destination


def make_file(path, data=b"video"):
    path.write_bytes(data)
    return path


def test_render_scene_prepares_four_step_workflow_and_saves_output(tmp_path):
    image = make_file(tmp_path / "source.png", b"png")
    output = make_file(tmp_path / "render.mp4")
    job = RenderJob(
        image_path=image,
        prompt="happy cat",
        negative_prompt="blur",
        output_dir=tmp_path / "assets",
    )
    assets = Assets({output: {"duration": 2.0, "width": 512, "height": 512, "fps": 8}})
    queue = Queue([output])
    progress = Progress()
    engine = VideoEngine(
        Workflow(),
        queue,
        progress,
        assets,
        poll_interval=0,
        validation=VideoValidationConfig(),
    )

    result = engine.render_scene(job)

    assert result == tmp_path / "assets" / "render.mp4"
    assert queue.submitted[0]["image_path"] == str(image)
    assert queue.submitted[0]["prompt"] == "happy cat"
    assert queue.submitted[0]["negative_prompt"] == "blur"
    assert queue.submitted[0]["steps"] == 4
    assert queue.submitted[0]["four_step_mode"] is True
    assert engine.metrics.vram_usage_mb == 1234
    assert engine.metrics.fps == 8
    assert engine.metrics.render_duration_seconds >= 0
    assert any(event == "render_completed" for event, _ in progress.events)


def test_missing_output_retries_automatically(tmp_path):
    image = make_file(tmp_path / "source.png", b"png")
    missing = tmp_path / "missing.mp4"
    output = make_file(tmp_path / "render.mp4")
    job = RenderJob(
        image_path=image, prompt="retry", output_dir=tmp_path / "assets", max_retries=1
    )
    assets = Assets({output: {"duration": 2.0, "width": 512, "height": 512, "fps": 12}})
    queue = Queue([missing, output])
    progress = Progress()
    engine = VideoEngine(Workflow(), queue, progress, assets, poll_interval=0)

    assert engine.render_scene(job) == tmp_path / "assets" / "render.mp4"
    assert len(queue.submitted) == 2
    assert any(event == "render_retry" for event, _ in progress.events)


def test_validation_rejects_short_low_resolution_or_empty_video(tmp_path):
    image = make_file(tmp_path / "source.png", b"png")
    output = make_file(tmp_path / "bad.mp4")
    job = RenderJob(
        image_path=image, prompt="bad", output_dir=tmp_path / "assets", max_retries=0
    )
    assets = Assets({output: {"duration": 0.5, "width": 128, "height": 128, "fps": 4}})
    engine = VideoEngine(
        Workflow(), Queue([output]), Progress(), assets, poll_interval=0
    )

    with pytest.raises(TransientRenderError):
        engine.render_scene(job)
