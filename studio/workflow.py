"""ComfyUI/Wan 2.2 image-to-video workflow client."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import json
import mimetypes
import os
from pathlib import Path
import shutil
import time
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
import uuid

from .config import StudioConfig
from .logger import get_logger

WAN22_WORKFLOW_PATH = Path("workflows/wan22/wan22_i2v_api.json")
DEFAULT_NEGATIVE_PROMPT = (
    "unsafe, scary, violent, realistic injury, low quality, blurry, distorted, "
    "bad anatomy, text, watermark"
)
REQUIRED_NODES = {
    "load_image": ("97", "image"),
    "save_video": ("108", "filename_prefix"),
    "wan_i2v": ("129:98", "width", "height", "length", "start_image"),
    "positive_prompt": ("129:93", "text"),
    "negative_prompt": ("129:89", "text"),
    "seed": ("129:86", "noise_seed"),
    "duration": ("129:161", "value"),
    "fps": ("129:162", "value"),
    "four_step_lora": ("129:131", "value"),
    "normal_steps": ("129:128",),
    "fast_steps": ("129:118",),
}
QUALITY_PRESETS = {
    "Hızlı Test": {
        "four_step": True,
        "steps": 4,
        "duration_seconds": 5,
        "fps": 16,
        "width": 640,
        "height": 640,
    },
    "Kaliteli Video": {
        "four_step": False,
        "steps": 20,
        "duration_seconds": 5,
        "fps": 16,
        "width": 640,
        "height": 640,
    },
}


class WorkflowError(RuntimeError):
    """Base error for ComfyUI workflow failures."""


class ComfyUIUnavailableError(WorkflowError):
    """Raised when ComfyUI cannot be reached or returns invalid health data."""


class WorkflowValidationError(WorkflowError):
    """Raised when the workflow JSON does not contain required nodes/inputs."""


class WorkflowTimeoutError(WorkflowError):
    """Raised when rendering exceeds the configured maximum timeout."""


class WorkflowExecutionError(WorkflowError):
    """Raised when ComfyUI reports a workflow execution error."""


@dataclass(slots=True)
class WorkflowRequest:
    """Input data required to run an image-to-video workflow."""

    prompt: str
    image_path: Path | None = None
    duration_seconds: int = 5
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class WorkflowResult:
    """Output data produced by a workflow run."""

    output_path: Path | None
    metadata: dict[str, Any] = field(default_factory=dict)


class WorkflowRunner(Protocol):
    def run(
        self, request: WorkflowRequest, tracker: Any | None = None
    ) -> WorkflowResult:
        """Execute a workflow request."""


class ComfyHttpClient:
    """Small urllib-based ComfyUI client with explicit timeouts."""

    def __init__(self, base_url: str, timeout_seconds: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout_seconds = timeout_seconds

    def get_json(self, path: str) -> dict[str, Any]:
        return self._json_request("GET", path)

    def post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._json_request("POST", path, payload)

    def upload_image(self, path: Path) -> dict[str, Any]:
        boundary = f"----MinikFistik{uuid.uuid4().hex}"
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body = b"".join(
            [
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="image"; filename="{path.name}"\r\n'.encode(),
                f"Content-Type: {content_type}\r\n\r\n".encode(),
                path.read_bytes(),
                f"\r\n--{boundary}\r\n".encode(),
                b'Content-Disposition: form-data; name="type"\r\n\r\ninput',
                f"\r\n--{boundary}--\r\n".encode(),
            ]
        )
        req = Request(
            urljoin(self.base_url, "upload/image"),
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urlopen(req, timeout=self.timeout_seconds) as response:
                return _decode_json(response.read())
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise ComfyUIUnavailableError("ComfyUI bağlantısı kurulamadı.") from exc

    def download_file(
        self, filename: str, subfolder: str = "", file_type: str = "output"
    ) -> bytes:
        query = urlencode(
            {"filename": filename, "subfolder": subfolder, "type": file_type}
        )
        try:
            with urlopen(
                urljoin(self.base_url, f"view?{query}"), timeout=self.timeout_seconds
            ) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise WorkflowExecutionError("Oluşan video dosyası indirilemedi.") from exc

    def _json_request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(
            urljoin(self.base_url, path.lstrip("/")),
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(req, timeout=self.timeout_seconds) as response:
                return _decode_json(response.read())
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise ComfyUIUnavailableError("ComfyUI bağlantısı kurulamadı.") from exc


class ComfyWorkflow:
    """Production ComfyUI Wan 2.2 Image-to-Video workflow runner."""

    def __init__(
        self,
        config: StudioConfig | None = None,
        *,
        comfyui_url: str | None = None,
        workflow_path: str | Path | None = None,
        runtime_directory: str | Path = "runtime",
        client: Any | None = None,
        poll_interval_seconds: float = 2.0,
        render_timeout_seconds: float = 1800.0,
    ) -> None:
        self.config = config or StudioConfig.from_env()
        self.comfyui_url = (
            comfyui_url
            or os.getenv("COMFYUI_URL")
            or self.config.comfyui_url
            or "http://127.0.0.1:8188"
        )
        self.workflow_path = Path(workflow_path or WAN22_WORKFLOW_PATH)
        self.runtime_directory = Path(runtime_directory)
        self.inputs_directory = self.runtime_directory / "inputs"
        self.outputs_directory = self.runtime_directory / "outputs"
        self.manifests_directory = self.runtime_directory / "manifests"
        self.client = client or ComfyHttpClient(self.comfyui_url)
        self.poll_interval_seconds = max(0.25, float(poll_interval_seconds))
        self.render_timeout_seconds = max(1.0, float(render_timeout_seconds))
        self.logger = get_logger("workflow")
        for directory in (
            self.inputs_directory,
            self.outputs_directory,
            self.manifests_directory,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def health_check(self) -> dict[str, Any]:
        try:
            stats = self.client.get_json("system_stats")
            devices = stats.get("devices", []) if isinstance(stats, dict) else []
            return {"ok": True, "comfyui": True, "gpu": bool(devices), "details": stats}
        except WorkflowError as exc:
            return {"ok": False, "comfyui": False, "gpu": False, "error": str(exc)}

    def run(
        self, request: WorkflowRequest, tracker: Any | None = None
    ) -> WorkflowResult:
        if request.image_path is None:
            raise WorkflowValidationError("Başlangıç görseli zorunludur.")
        self._notify(tracker, "running", 5.0, "ComfyUI bağlantısı kontrol ediliyor")
        stats = self.client.get_json("system_stats")
        if not isinstance(stats, dict):
            raise ComfyUIUnavailableError("ComfyUI bağlantısı kurulamadı.")
        workflow = self.prepare_workflow(request)
        self._notify(tracker, "running", 15.0, "Başlangıç görseli yükleniyor")
        uploaded = self.client.upload_image(Path(request.metadata["input_image_path"]))
        comfy_filename = self._uploaded_filename(uploaded)
        self.apply_uploaded_image(workflow, comfy_filename)
        self._notify(tracker, "running", 25.0, "Video üretimi başlatılıyor")
        prompt_response = self.client.post_json("prompt", {"prompt": workflow})
        prompt_id = self._prompt_id(prompt_response)
        history = self.poll_history(prompt_id, tracker)
        video_info = self.locate_save_video(history, prompt_id)
        output_path = self.copy_output(
            video_info, request.metadata.get("filename_prefix", prompt_id)
        )
        self._notify(tracker, "completed", 100.0, "Video hazır")
        return WorkflowResult(
            output_path,
            {
                "prompt_id": prompt_id,
                "history": history,
                "comfyui_url": self.comfyui_url,
                "system_stats": stats,
            },
        )

    def prepare_workflow(self, request: WorkflowRequest) -> dict[str, Any]:
        workflow = self.load_workflow()
        self.validate_workflow(workflow)
        metadata = dict(request.metadata)
        preset_name = str(metadata.get("quality_preset", "Hızlı Test"))
        preset = QUALITY_PRESETS.get(preset_name, QUALITY_PRESETS["Hızlı Test"])
        duration = int(metadata.get("duration_seconds") or preset["duration_seconds"])
        fps = int(metadata.get("fps") or preset["fps"])
        width = int(metadata.get("width") or preset["width"])
        height = int(metadata.get("height") or preset["height"])
        seed = int(metadata.get("seed") or 1)
        prefix = str(
            metadata.get("filename_prefix") or f"minikfistik_{uuid.uuid4().hex[:8]}"
        )
        self._set_input(workflow, "97", "image", "__uploaded_later__")
        self._set_input(
            workflow,
            "129:93",
            "text",
            metadata.get("positive_prompt") or request.prompt,
        )
        self._set_input(
            workflow,
            "129:89",
            "text",
            metadata.get("negative_prompt") or DEFAULT_NEGATIVE_PROMPT,
        )
        self._set_input(workflow, "129:161", "value", duration)
        self._set_input(workflow, "129:162", "value", fps)
        self._set_input(workflow, "129:86", "noise_seed", seed)
        self._set_input(workflow, "108", "filename_prefix", prefix)
        self._set_input(workflow, "129:98", "width", width)
        self._set_input(workflow, "129:98", "height", height)
        self._set_input(workflow, "129:98", "length", max(1, duration * fps))
        self._set_input(workflow, "129:131", "value", bool(preset["four_step"]))
        self._set_steps(workflow, "129:118", int(preset["steps"]))
        self._set_steps(
            workflow,
            "129:128",
            20 if preset_name == "Kaliteli Video" else int(preset["steps"]),
        )
        return workflow

    def load_workflow(self) -> dict[str, Any]:
        try:
            data = json.loads(self.workflow_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise WorkflowValidationError(
                f"Workflow dosyası bulunamadı: {self.workflow_path}"
            ) from exc
        except json.JSONDecodeError as exc:
            raise WorkflowValidationError(
                "Workflow JSON dosyası geçerli değil."
            ) from exc
        if not isinstance(data, dict):
            raise WorkflowValidationError("Workflow JSON kök nesnesi geçerli değil.")
        return deepcopy(data)

    def validate_workflow(self, workflow: dict[str, Any]) -> None:
        for label, spec in REQUIRED_NODES.items():
            node_id, *inputs = spec
            if node_id not in workflow or not isinstance(workflow[node_id], dict):
                raise WorkflowValidationError(f"Workflow düğümü eksik: {label}")
            node_inputs = workflow[node_id].get("inputs")
            if inputs and not isinstance(node_inputs, dict):
                raise WorkflowValidationError(f"Workflow girdileri eksik: {label}")
            for input_name in inputs:
                if input_name not in node_inputs:
                    raise WorkflowValidationError(
                        f"Workflow girdisi eksik: {label}.{input_name}"
                    )

    def apply_uploaded_image(
        self, workflow: dict[str, Any], comfy_filename: str
    ) -> None:
        self._set_input(workflow, "97", "image", comfy_filename)

    def poll_history(
        self, prompt_id: str, tracker: Any | None = None
    ) -> dict[str, Any]:
        deadline = time.monotonic() + self.render_timeout_seconds
        while time.monotonic() <= deadline:
            queue = self.client.get_json("queue")
            self._raise_if_cancelled(queue, prompt_id)
            history = self.client.get_json(f"history/{prompt_id}")
            if prompt_id in history:
                entry = history[prompt_id]
                status = entry.get("status", {}) if isinstance(entry, dict) else {}
                if (
                    status.get("status_str") in {"error", "failed"}
                    or status.get("completed") is False
                    and status.get("messages")
                ):
                    raise WorkflowExecutionError(
                        "ComfyUI video üretimini tamamlayamadı."
                    )
                if self._has_save_video(entry):
                    return history
            self._notify(tracker, "running", 50.0, "Video hazırlanıyor")
            time.sleep(self.poll_interval_seconds)
        raise WorkflowTimeoutError("Video üretimi zaman aşımına uğradı.")

    def locate_save_video(
        self, history: dict[str, Any], prompt_id: str
    ) -> dict[str, Any]:
        entry = history.get(prompt_id, {})
        outputs = entry.get("outputs", {}) if isinstance(entry, dict) else {}
        save_output = outputs.get("108") or outputs.get(108)
        candidates: list[dict[str, Any]] = []
        if isinstance(save_output, dict):
            for key in ("videos", "gifs", "images"):
                values = save_output.get(key, [])
                if isinstance(values, list):
                    candidates.extend(v for v in values if isinstance(v, dict))
        if not candidates:
            raise WorkflowExecutionError("Oluşan video dosyası bulunamadı.")
        for candidate in candidates:
            if str(candidate.get("filename", "")).lower().endswith(".mp4"):
                return candidate
        return candidates[0]

    def copy_output(self, video_info: dict[str, Any], prefix: str) -> Path:
        filename = str(video_info.get("filename") or f"{prefix}.mp4")
        source_path = (
            Path(str(video_info.get("path", ""))) if video_info.get("path") else None
        )
        destination = self.outputs_directory / Path(filename).name
        if source_path and source_path.exists():
            shutil.copy2(source_path, destination)
        else:
            data = self.client.download_file(
                filename,
                str(video_info.get("subfolder", "")),
                str(video_info.get("type", "output")),
            )
            destination.write_bytes(data)
        if not destination.exists() or destination.stat().st_size <= 0:
            raise WorkflowExecutionError("Oluşan video dosyası doğrulanamadı.")
        return destination

    def _set_input(
        self, workflow: dict[str, Any], node_id: str, name: str, value: Any
    ) -> None:
        try:
            workflow[node_id]["inputs"][name] = value
        except KeyError as exc:
            raise WorkflowValidationError(
                f"Workflow girdisi eksik: {node_id}.{name}"
            ) from exc

    def _set_steps(self, workflow: dict[str, Any], node_id: str, value: int) -> None:
        inputs = workflow[node_id].setdefault("inputs", {})
        if "steps" in inputs:
            inputs["steps"] = value
        elif "value" in inputs:
            inputs["value"] = value
        else:
            inputs["steps"] = value

    def _uploaded_filename(self, payload: dict[str, Any]) -> str:
        filename = payload.get("name") or payload.get("filename")
        if not filename:
            raise WorkflowExecutionError("ComfyUI görsel yükleme yanıtı geçersiz.")
        return str(filename)

    def _prompt_id(self, payload: dict[str, Any]) -> str:
        prompt_id = payload.get("prompt_id")
        if not prompt_id:
            raise WorkflowExecutionError("ComfyUI prompt_id döndürmedi.")
        return str(prompt_id)

    def _has_save_video(self, entry: dict[str, Any]) -> bool:
        outputs = entry.get("outputs", {}) if isinstance(entry, dict) else {}
        return "108" in outputs or 108 in outputs

    def _raise_if_cancelled(self, queue: dict[str, Any], prompt_id: str) -> None:
        running = queue.get("queue_running", []) if isinstance(queue, dict) else []
        pending = queue.get("queue_pending", []) if isinstance(queue, dict) else []
        text = json.dumps({"running": running, "pending": pending})
        if prompt_id not in text and queue.get("canceled"):
            raise WorkflowExecutionError("Video üretimi iptal edildi.")

    def _notify(
        self, tracker: Any | None, status: str, percent: float, message: str
    ) -> None:
        if tracker is None:
            return
        if hasattr(tracker, "notify"):
            tracker.notify(status=status, percent=percent, message=message)
        elif hasattr(tracker, "update"):
            tracker.update(status, {"percent": percent, "message": message})


def _decode_json(data: bytes) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ComfyUIUnavailableError("ComfyUI geçersiz JSON yanıtı döndürdü.") from exc
    if not isinstance(value, dict):
        raise ComfyUIUnavailableError("ComfyUI yanıtı beklenen biçimde değil.")
    return value
