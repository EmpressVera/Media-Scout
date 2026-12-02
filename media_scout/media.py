"""Decode local media and provide segment timestamps for video search."""

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv"}
VIDEO_SEGMENT_SECONDS = 30


def media_kind(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in VIDEO_SUFFIXES:
        return "video"
    return None


def read_image(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def thumbnail(image: Image.Image) -> bytes:
    preview = image.copy()
    preview.thumbnail((360, 220), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    preview.save(output, format="JPEG", quality=80)
    return output.getvalue()


def read_clips(path: Path, frames_per_clip: int):
    import cv2

    capture = cv2.VideoCapture(str(path))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not capture.isOpened() or not all(math.isfinite(n) and n > 0 for n in (fps, count)):
            raise ValueError("Could not read video duration or frame rate.")
        frame_count = int(count)
        step = max(1, round(fps * VIDEO_SEGMENT_SECONDS))
        for start in range(0, frame_count, step):
            end = min(start + step, frame_count)
            frames = []
            previous_index = -1
            for index in np.linspace(start, end - 1, frames_per_clip).round().astype(int):
                if index == previous_index:
                    frames.append(frames[-1])
                    continue
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(index))
                ok, pixels = capture.read()
                if not ok:
                    raise ValueError(f"Could not decode near {index / fps:.1f}s.")
                height, width = pixels.shape[:2]
                scale = min(1, 448 / max(height, width))
                if scale < 1:
                    size = (max(1, round(width * scale)), max(1, round(height * scale)))
                    pixels = cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)
                frames.append(Image.fromarray(cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB)))
                previous_index = index
            yield start / fps, end / fps, frames
    finally:
        capture.release()
