import base64
import io
import json
import os
import re
import socket
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from PIL import Image

MODEL_FILES = {
    "paddle-vl": ("PaddleOCR-VL-1.6-GGUF", "PaddleOCR-VL-1.6-GGUF.gguf", "PaddleOCR-VL-1.6-GGUF-mmproj.gguf"),
    "qwen-vl": ("Qwen3-VL-2B-Instruct-GGUF", "Qwen3VL-2B-Instruct-Q4_K_M.gguf", "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf"),
}


class InferenceError(RuntimeError):
    pass


class LlamaServer:
    def __init__(self, model: str, models: Path, archive: Path, threads: int, timeout: int, *, gpu_layers=0,
                 image_tokens=512, image_side=1152):
        self.model = model
        self.models = models
        self.archive = archive
        self.threads = threads
        self.timeout = timeout
        self.gpu_layers = gpu_layers
        self.image_tokens = image_tokens
        self.image_side = image_side
        self.http = build_opener(ProxyHandler({}))
        self.process = None

    def __enter__(self):
        self.directory = TemporaryDirectory(prefix="stockpilot-vlm-")
        directory = Path(self.directory.name)
        try:
            if self.archive.is_dir():
                executable = self.archive / "llama-server"
            else:
                archives = [self.archive]
                if self.gpu_layers:
                    archives += list(self.archive.parent.glob("cudart-*.tar.gz"))
                for path in archives:
                    with tarfile.open(path) as bundle:
                        bundle.extractall(directory, filter="data")
                executable = next(directory.glob("*/llama-server"))
            origin, weights, vision = MODEL_FILES[self.model]
            bundle_path = self.models / origin
            with socket.socket() as reserved:
                reserved.bind(("127.0.0.1", 0))
                port = reserved.getsockname()[1]
            self.base = f"http://127.0.0.1:{port}"
            hardware = ["--flash-attn", "off"] if self.gpu_layers else ["--no-mmproj-offload"]
            command = [str(executable), "-m", str(bundle_path / weights), "--mmproj", str(bundle_path / vision),
                       "--host", "127.0.0.1", "--port", str(port), "--ctx-size", "4096", "--parallel", "1",
                       "--threads", str(self.threads), "--threads-batch", str(self.threads),
                       "--n-gpu-layers", str(self.gpu_layers), "--image-max-tokens", str(self.image_tokens),
                       "--load-mode", "none", "--no-warmup", "--no-ui", "-lv", "5", *hardware]
            if self.model == "paddle-vl":
                command.extend(["--chat-template-file", str(bundle_path / "chat_template.jinja")])
            self.log = directory / "runtime.log"
            began = perf_counter()
            with self.log.open("wb") as log:
                lib_dirs = [str(executable.parent), *(str(item.parent) for item in directory.rglob("libcudart.so.*"))]
                inherited_libs = os.environ.get("LD_LIBRARY_PATH")
                if inherited_libs:
                    lib_dirs.append(inherited_libs)
                environment = {"PATH": os.defpath, "LD_LIBRARY_PATH": ":".join(sorted(set(lib_dirs)))}
                if self.gpu_layers and os.environ.get("CUDA_CACHE_PATH"):
                    environment.update(CUDA_CACHE_PATH=os.environ["CUDA_CACHE_PATH"], CUDA_CACHE_MAXSIZE=str(768 * 1024**2))
                self.process = subprocess.Popen(command, stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=environment)
            deadline = monotonic() + (240 if self.gpu_layers else 90)
            while monotonic() < deadline and self.process.poll() is None:
                try:
                    with self.http.open(self.base + "/health", timeout=1) as response:
                        if response.status == 200:
                            self.load_seconds = perf_counter() - began
                            return self
                except (OSError, URLError):
                    sleep(.2)
            raise InferenceError("MODEL_UNAVAILABLE: " + self.log.read_bytes()[-2600:].decode(errors="replace"))
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=4)
        self.directory.cleanup()

    def peak_rss_mib(self) -> float | None:
        status = Path(f"/proc/{self.process.pid}/status")
        try:
            with status.open(encoding="ascii") as stream:
                return next(float(line.split()[1]) / 1024 for line in stream if line.startswith("VmHWM:"))
        except (OSError, StopIteration):
            return None

    def effective_device(self) -> str:
        logs = self.log.read_bytes().lower()
        if self.gpu_layers:
            confirmed = re.search(rb"offloaded\s+[1-9][0-9]*/", logs) or b"cuda0 model buffer size" in logs
            if b"cuda0" not in logs or not confirmed:
                raise InferenceError("GPU_UNAVAILABLE: aucune couche CUDA observée dans les journaux")
            return "cuda"
        return "cpu"

    def predict(self, image: Image.Image, instruction: str, *, schema: dict | None = None, max_tokens: int = 1000):
        reduced = image.copy()
        reduced.thumbnail((self.image_side, self.image_side))
        jpeg = io.BytesIO()
        reduced.convert("RGB").save(jpeg, format="JPEG", quality=92)
        data_url = "data:image/jpeg;base64," + base64.b64encode(jpeg.getvalue()).decode("ascii")
        data = {
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": data_url}},
                {"type": "text", "text": instruction},
            ]}],
            "temperature": 0, "seed": 7162, "max_tokens": max_tokens, "stream": False,
            "cache_prompt": False,
        }
        if schema is not None:
            data["response_format"] = {"type": "json_schema", "json_schema": {"name": "document", "strict": True, "schema": schema}}
        request = Request(self.base + "/v1/chat/completions", data=json.dumps(data).encode(),
                          headers={"Content-Type": "application/json"})
        try:
            with self.http.open(request, timeout=self.timeout) as response:
                reply = json.loads(response.read(1024 * 1024 + 1))
        except HTTPError as error:
            raise InferenceError(f"INFERENCE_HTTP_{error.code}: {error.read(1500).decode(errors='replace')}") from None
        except (TimeoutError, URLError) as error:
            timeout = isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError)
            raise InferenceError("MODEL_TIMEOUT" if timeout else "MODEL_UNAVAILABLE") from None
        try:
            choice = reply["choices"][0]
            return choice["message"]["content"] or "", choice["finish_reason"], reply.get("usage", {})
        except (KeyError, IndexError, TypeError):
            raise InferenceError("INVALID_MODEL_RESPONSE") from None
