import json
from pathlib import Path

import pytest

from studio.workflow import (
    ComfyUIUnavailableError,
    ComfyWorkflow,
    WorkflowRequest,
    WorkflowTimeoutError,
    WorkflowValidationError,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


class FakeClient:
    def __init__(self, output_path=None, history_after=1):
        self.output_path = output_path
        self.history_after = history_after
        self.gets = []
        self.posts = []
        self.uploads = []
        self.downloads = []
        self.history_calls = 0

    def get_json(self, path):
        self.gets.append(path)
        if path == "system_stats":
            return {"devices": [{"name": "gpu"}]}
        if path == "queue":
            return {"queue_running": [["prompt-1"]], "queue_pending": []}
        if path == "history/prompt-1":
            self.history_calls += 1
            if self.history_calls < self.history_after:
                return {}
            return {
                "prompt-1": {
                    "status": {"completed": True},
                    "outputs": {
                        "108": {
                            "videos": [
                                {
                                    "filename": "wan.mp4",
                                    "type": "output",
                                    "subfolder": "",
                                }
                            ]
                        }
                    },
                }
            }
        return {}

    def post_json(self, path, payload):
        self.posts.append((path, payload))
        return {"prompt_id": "prompt-1"}

    def upload_image(self, path):
        self.uploads.append(path)
        return {"name": "uploaded.png"}

    def download_file(self, filename, subfolder="", file_type="output"):
        self.downloads.append((filename, subfolder, file_type))
        return b"mp4 data"


def make_workflow(tmp_path):
    source = Path("workflows/wan22/wan22_i2v_api.json")
    target = tmp_path / "workflow.json"
    target.write_text(source.read_text(), encoding="utf-8")
    return target


def make_image(tmp_path):
    path = tmp_path / "start.png"
    path.write_bytes(PNG)
    return path


def make_request(tmp_path, **metadata):
    image = make_image(tmp_path)
    base = {
        "input_image_path": str(image),
        "positive_prompt": "happy child animation",
        "negative_prompt": "unsafe",
        "duration_seconds": 5,
        "fps": 16,
        "width": 640,
        "height": 640,
        "seed": 42,
        "filename_prefix": "test_video",
        "quality_preset": "Hızlı Test",
    }
    base.update(metadata)
    return WorkflowRequest("happy child animation", image, 5, base)


def test_workflow_json_loading_and_node_validation(tmp_path):
    workflow = ComfyWorkflow(
        workflow_path=make_workflow(tmp_path),
        runtime_directory=tmp_path,
        client=FakeClient(),
    )
    data = workflow.load_workflow()
    workflow.validate_workflow(data)
    assert "97" in data
    data.pop("97")
    with pytest.raises(WorkflowValidationError):
        workflow.validate_workflow(data)


def test_prepare_workflow_replaces_nodes_and_fast_preset(tmp_path):
    client = FakeClient()
    workflow = ComfyWorkflow(
        workflow_path=make_workflow(tmp_path), runtime_directory=tmp_path, client=client
    )
    prepared = workflow.prepare_workflow(make_request(tmp_path))
    assert prepared["97"]["inputs"]["image"] == "__uploaded_later__"
    assert prepared["129:93"]["inputs"]["text"] == "happy child animation"
    assert prepared["129:89"]["inputs"]["text"] == "unsafe"
    assert prepared["129:161"]["inputs"]["value"] == 5
    assert prepared["129:162"]["inputs"]["value"] == 16
    assert prepared["129:86"]["inputs"]["noise_seed"] == 42
    assert prepared["108"]["inputs"]["filename_prefix"] == "test_video"
    assert prepared["129:131"]["inputs"]["value"] is True
    assert prepared["129:118"]["inputs"]["steps"] == 4


def test_quality_preset_disables_four_step_lora(tmp_path):
    workflow = ComfyWorkflow(
        workflow_path=make_workflow(tmp_path),
        runtime_directory=tmp_path,
        client=FakeClient(),
    )
    prepared = workflow.prepare_workflow(
        make_request(tmp_path, quality_preset="Kaliteli Video")
    )
    assert prepared["129:131"]["inputs"]["value"] is False
    assert prepared["129:128"]["inputs"]["steps"] == 20


def test_run_posts_prompt_parses_prompt_id_polls_history_and_downloads(tmp_path):
    client = FakeClient(history_after=2)
    workflow = ComfyWorkflow(
        workflow_path=make_workflow(tmp_path),
        runtime_directory=tmp_path,
        client=client,
        poll_interval_seconds=0.25,
    )
    result = workflow.run(make_request(tmp_path))
    assert client.gets[0] == "system_stats"
    assert client.uploads
    assert client.posts[0][0] == "prompt"
    submitted = client.posts[0][1]["prompt"]
    assert submitted["97"]["inputs"]["image"] == "uploaded.png"
    assert "queue" in client.gets
    assert "history/prompt-1" in client.gets
    assert client.downloads == [("wan.mp4", "", "output")]
    assert result.output_path and result.output_path.exists()
    assert result.output_path.read_bytes() == b"mp4 data"


def test_timeout_and_comfyui_unavailable(tmp_path):
    class NeverClient(FakeClient):
        def get_json(self, path):
            if path == "history/prompt-1":
                return {}
            return super().get_json(path)

    workflow = ComfyWorkflow(
        workflow_path=make_workflow(tmp_path),
        runtime_directory=tmp_path,
        client=NeverClient(),
        poll_interval_seconds=0.25,
        render_timeout_seconds=0.3,
    )
    with pytest.raises(WorkflowTimeoutError):
        workflow.run(make_request(tmp_path))

    class DownClient(FakeClient):
        def get_json(self, path):
            raise ComfyUIUnavailableError("ComfyUI bağlantısı kurulamadı.")

    workflow = ComfyWorkflow(
        workflow_path=make_workflow(tmp_path),
        runtime_directory=tmp_path,
        client=DownClient(),
    )
    with pytest.raises(ComfyUIUnavailableError):
        workflow.run(make_request(tmp_path))


def test_malformed_workflow_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"97": {"inputs": {}}}), encoding="utf-8")
    workflow = ComfyWorkflow(
        workflow_path=bad, runtime_directory=tmp_path, client=FakeClient()
    )
    with pytest.raises(WorkflowValidationError):
        workflow.prepare_workflow(make_request(tmp_path))
