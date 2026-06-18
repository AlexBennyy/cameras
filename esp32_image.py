"""ESP32-C6 LCD image helpers — scale_down_to_fit for 320×172 landscape."""

from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image

# Waveshare ESP32-C6-LCD 1.47", rotation 1 (landscape)
ESP32_WIDTH = 320
ESP32_HEIGHT = 172
RGB565_FRAME_BYTES = ESP32_WIDTH * ESP32_HEIGHT * 2
JPEG_QUALITY = 95


def scale_down_to_fit(img: Image.Image, width: int, height: int) -> Image.Image:
    """Shrink to fit inside width×height, keep aspect ratio, letterbox on black."""
    img = img.copy()
    img.thumbnail((width, height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (width, height), (0, 0, 0))
    canvas.paste(img, ((width - img.width) // 2, (height - img.height) // 2))
    return canvas


def esp32_rgb565_bytes(
    source: Path | str | Image.Image,
    width: int = ESP32_WIDTH,
    height: int = ESP32_HEIGHT,
) -> bytes:
    """Return little-endian RGB565 frame (same pixels as embed_photos.py)."""
    if isinstance(source, Image.Image):
        img = source.convert("RGB")
    else:
        img = Image.open(source).convert("RGB")

    img = scale_down_to_fit(img, width, height)
    out = bytearray()
    for r, g, b in img.getdata():
        color = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        out.extend(struct.pack("<H", color))
    return bytes(out)


def esp32_jpeg_bytes(
    source: Path | str | Image.Image,
    width: int = ESP32_WIDTH,
    height: int = ESP32_HEIGHT,
    quality: int = JPEG_QUALITY,
) -> bytes:
    """Baseline 320×172 JPEG (browser preview only; ESP32 uses RGB565)."""
    if isinstance(source, Image.Image):
        img = source.convert("RGB")
    else:
        img = Image.open(source).convert("RGB")

    img = scale_down_to_fit(img, width, height)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True, progressive=False)
    return buf.getvalue()
