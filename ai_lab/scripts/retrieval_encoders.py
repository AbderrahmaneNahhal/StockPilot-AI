"""Local, one-checkpoint-at-a-time text, vision and pair encoders."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from PIL import Image
import psutil
import torch
from torch.nn.functional import normalize
from transformers import AutoImageProcessor, AutoModel, AutoModelForSequenceClassification, AutoTokenizer

from fetch_retrieval_models import ASSETS, REGISTRY


class Encoder:
    def __init__(self, name, device, threads=4):
        self.name = name
        self.device = torch.device(device)
        self.metadata = REGISTRY[name]
        checkpoint = ASSETS / name
        manifest = checkpoint / "verified.json"
        if not manifest.is_file() or json.loads(manifest.read_bytes()) != self.metadata:
            raise ValueError("Modèle local et manifeste vérifié requis.")
        torch.set_num_threads(threads)
        if self.device.type == "cuda":
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA_UNAVAILABLE")
            torch.cuda.reset_peak_memory_stats()
        start = perf_counter()
        self.tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True, trust_remote_code=False)
        architecture = AutoModelForSequenceClassification if name == "reranker" else AutoModel
        self.model = architecture.from_pretrained(
            checkpoint, local_files_only=True, trust_remote_code=False, weights_only=True,
            dtype=torch.float32, attn_implementation="eager",
            use_safetensors=name != "bge",
        ).eval().to(self.device)
        self.image_processor = (AutoImageProcessor.from_pretrained(checkpoint, local_files_only=True, use_fast=False)
                                if name == "siglip" else None)
        self.synchronize()
        self.load_seconds = perf_counter() - start

    def synchronize(self):
        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)

    def features(self, values):
        if not isinstance(values, torch.Tensor):
            values = values.pooler_output
        if values.ndim != 2 or values.shape[-1] != self.metadata["dimensions"] or not torch.isfinite(values).all():
            raise ValueError("Vecteur incompatible avec le manifeste du modèle.")
        return normalize(values.float(), p=2, dim=-1).cpu().tolist()

    @torch.inference_mode()
    def text(self, values, *, query):
        if self.name == "e5":
            prefix = "query: " if query else "passage: "
            values = [prefix + item for item in values]
        if self.name == "siglip":
            values = [value.lower() for value in values]
        siglip = self.name == "siglip"
        batch = self.tokenizer(values, padding="max_length" if siglip else True,
                               max_length=64 if siglip else 192, truncation=True, return_tensors="pt").to(self.device)
        if siglip:
            return self.features(self.model.get_text_features(input_ids=batch["input_ids"]))
        hidden = self.model(**batch).last_hidden_state
        if self.name == "e5":
            mask = batch.attention_mask[..., None]
            hidden = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
        else:
            hidden = hidden[:, 0]
        return self.features(hidden)

    @torch.inference_mode()
    def images(self, values):
        if self.image_processor is None:
            raise ValueError("Ce modèle ne possède pas d’encodeur visuel.")
        images = []
        for value in values:
            with Image.open(BytesIO(value) if isinstance(value, bytes) else value) as source:
                if source.width * source.height > 16_000_000:
                    raise ValueError("Image supérieure à 16 mégapixels.")
                images.append(source.convert("RGB"))
        pixels = self.image_processor(images=images, return_tensors="pt").to(self.device)
        return self.features(self.model.get_image_features(**pixels))

    @torch.inference_mode()
    def rerank(self, pairs):
        batch = self.tokenizer(pairs, padding=True, truncation=True, max_length=256, return_tensors="pt").to(self.device)
        return self.model(**batch).logits.view(-1).float().cpu().tolist()

    def resources(self):
        memory = psutil.Process().memory_info()
        return {"load_seconds": self.load_seconds, "rss_mib": memory.rss / 1024**2,
                "peak_rss_mib": getattr(memory, "peak_wset", memory.rss) / 1024**2,
                "cuda_allocated_peak_mib": torch.cuda.max_memory_allocated() / 1024**2 if self.device.type == "cuda" else None,
                "cuda_reserved_peak_mib": torch.cuda.max_memory_reserved() / 1024**2 if self.device.type == "cuda" else None,
                "torch": torch.__version__, "cuda_runtime": torch.version.cuda if self.device.type == "cuda" else None,
                "device": torch.cuda.get_device_name() if self.device.type == "cuda" else "CPU", "dtype": "float32"}


def smoke(model, device, path, image=None):
    encoder = Encoder(model, device)
    lines = ["Cahier quadrillé à grands carreaux 96 pages", "دفتر مربعات ٩٦ صفحة", "bghit daftar moraba3at kbir"]
    if model == "reranker":
        encode = lambda items: encoder.rerank([(item, lines[0]) for item in items])
    else:
        encode = lambda items: encoder.text(items, query=True)
    encode(lines[:1])
    by_batch = {}
    for count in (1, 8):
        sample = [lines[index % 3] for index in range(count)]
        durations = []
        for _ in range(4):
            began = perf_counter()
            result = encode(sample)
            durations.append(perf_counter() - began)
        by_batch[str(count)] = {"median_seconds": median(durations), "items_per_second": count / median(durations)}
        if len(result) != count:
            raise ValueError("Nombre de sorties incorrect.")
    vision = None
    if image:
        encoder.images([image])
        durations = []
        for _ in range(4):
            began = perf_counter()
            encoder.images([image])
            durations.append(perf_counter() - began)
        vision = {"median_seconds": median(durations)}
    result = {"model": model, "metadata": REGISTRY[model], "batch": by_batch, "vision": vision, **encoder.resources()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "metadata"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=tuple(REGISTRY))
    parser.add_argument("device", choices=("cpu", "cuda"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    smoke(args.model, args.device, args.output, args.image)
