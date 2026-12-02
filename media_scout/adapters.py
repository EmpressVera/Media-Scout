"""The adapter contract and registry for local retrieval models."""

import hashlib
import json
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image


class MediaEmbedder(Protocol):
    id: str
    name: str
    device: str
    dimensions: int
    kinds: frozenset[str]
    video_frames: int

    @classmethod
    def fingerprint(cls, folder: Path) -> str: ...

    def embed_text(self, text: str) -> np.ndarray: ...

    def embed_image(self, image: Image.Image) -> np.ndarray: ...

    def embed_video(self, frames: list[Image.Image]) -> np.ndarray: ...


class Clipstral:
    id = "clipstral"
    name = "Mistral Clipstral"
    dimensions = 1024
    kinds = frozenset({"image", "video"})
    video_frames = 16

    @classmethod
    def fingerprint(cls, folder: Path) -> str:
        required = (
            "config.json", "tokenizer.json", "tokenizer_config.json",
            "preprocessor_config.json", "model.safetensors",
            "configuration_mistral_contrastive.py", "modeling_mistral_contrastive.py",
            "image_processing_mistral_contrastive.py", "image_transforms.py",
        )
        missing = [name for name in required if not (folder / name).is_file()]
        if missing:
            raise ValueError("Incomplete Clipstral folder. Missing " + ", ".join(missing))
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        if config.get("model_type") != "mistral_contrastive" or config.get("projection_dim") != 1024:
            raise ValueError("The folder does not contain a compatible Clipstral model.")
        digest = hashlib.sha256(b"clipstral:1:image448:video224")
        optional = ("special_tokens_map.json", "added_tokens.json")
        for name in (*required, *(name for name in optional if (folder / name).is_file())):
            path = folder / name
            digest.update(name.encode())
            if name.endswith(".safetensors"):
                stat = path.stat()
                digest.update(str((stat.st_size, stat.st_mtime_ns)).encode())
            else:
                digest.update(path.read_bytes())
        return digest.hexdigest()

    def __init__(self, folder: Path, device: str):
        import torch
        from transformers import AutoImageProcessor, AutoModel, AutoTokenizer

        if device not in {"auto", "cpu", "cuda"}:
            raise ValueError("Choose Auto, CPU, or NVIDIA CUDA.")
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA is unavailable. Choose CPU or install a CUDA build of PyTorch.")
        self.torch = torch
        self.device = "cuda" if device != "cpu" and torch.cuda.is_available() else "cpu"
        if self.device == "cpu":
            torch.set_num_threads(min(torch.get_num_threads(), 8))
        self.dtype = torch.float32
        if self.device == "cuda":
            self.dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        local = {"local_files_only": True, "trust_remote_code": True}
        self.tokenizer = AutoTokenizer.from_pretrained(str(folder), **local)
        self.image_processor = AutoImageProcessor.from_pretrained(str(folder), size=448, **local)
        self.video_processor = AutoImageProcessor.from_pretrained(str(folder), size=224, **local)
        self.model = AutoModel.from_pretrained(
            str(folder), dtype=self.dtype, use_safetensors=True, **local
        ).eval().to(self.device)

    def embed_text(self, text: str) -> np.ndarray:
        inputs = self.tokenizer(text, truncation=True, max_length=512, return_tensors="pt")
        with self.torch.inference_mode():
            features = self.model.get_text_features(
                inputs.input_ids.to(self.device), inputs.attention_mask.to(self.device)
            )
        return features[0].float().cpu().numpy()

    def embed_image(self, image: Image.Image) -> np.ndarray:
        pixels = self.image_processor([image])["pixel_values"]
        with self.torch.inference_mode():
            features = self.model.get_image_features(
                [pixel.to(device=self.device, dtype=self.dtype) for pixel in pixels]
            )
        return features[0].float().cpu().numpy()

    def embed_video(self, frames: list[Image.Image]) -> np.ndarray:
        pixels = self.video_processor(frames)["pixel_values"]
        clip = self.torch.stack(list(pixels)).to(device=self.device, dtype=self.dtype)
        with self.torch.inference_mode():
            features = self.model.get_video_features([clip])
        return features[0].float().cpu().numpy()


ADAPTERS = {adapter.id: adapter for adapter in (Clipstral,)}
