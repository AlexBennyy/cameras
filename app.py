"""
Photo gallery server for browser + ESP32-C6 LCD (172×320 panel, landscape).

ESP32 requirements (photosAlbum.ino):
  - GET http://HOST:5000/1 … /N  →  raw JPEG bytes (not HTML)
  - Size: 320 × 172 px (landscape, LCD_ROTATION=1)
  - Format: baseline JPEG, RGB, quality 95, subsampling 4:4:4
  - Keep each file under ~128 KB

Browser:
  - GET /           → HTML gallery
  - GET /view/1     → HTML photo page (optional)
  - GET /photos/…   → original files

Usage:
  pip install flask pillow
  python gallery_esp32.py

Set PHOTOS_DIR to your image folder.
"""

from __future__ import annotations

import io
from pathlib import Path

from flask import Flask, abort, render_template_string, send_file

from esp32_image import ESP32_HEIGHT, ESP32_WIDTH, esp32_jpeg_bytes

PHOTOS_DIR = Path(__file__).resolve().parent / "photos"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

app = Flask(__name__)

GALLERY_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Photo Gallery</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 1rem; background: #111; color: #eee; }
    h1 { font-size: 1.25rem; }
    .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 12px; }
    .photo-card img { width: 100%; border-radius: 8px; display: block; }
    .meta { font-size: 0.8rem; color: #aaa; margin-top: 4px; }
  </style>
</head>
<body>
  <h1>Photo Gallery</h1>
  <p>ESP32 slideshow: <code>/1</code> … <code>/{{ photos|length }}</code> (320×172 JPEG)</p>
  <div class="gallery">
    {% for i, name in photos %}
      <a href="/view/{{ i }}" class="photo-card">
        <img src="/photos/{{ name }}" alt="{{ name }}" loading="lazy">
        <div class="meta">{{ i }}. {{ name }}</div>
      </a>
    {% endfor %}
  </div>
</body>
</html>
"""

VIEW_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Photo {{ index }} / {{ total }}</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; background: #111; color: #eee; text-align: center; }
    img { max-width: 100%; max-height: 80vh; margin-top: 1rem; }
    nav { padding: 1rem; display: flex; justify-content: space-between; }
    a { color: #6cf; }
  </style>
</head>
<body>
  <nav>
    {% if prev %}<a href="/view/{{ prev }}">← Prev</a>{% else %}<span></span>{% endif %}
    <span>{{ index }} / {{ total }}</span>
    {% if next %}<a href="/view/{{ next }}">Next →</a>{% else %}<span></span>{% endif %}
  </nav>
  <img src="/photos/{{ filename }}" alt="{{ filename }}">
  <p><a href="/">Gallery</a> · ESP32: <a href="/{{ index }}">/{{ index }}</a> (320×172 JPEG)</p>
</body>
</html>
"""


def list_photos() -> list[Path]:
    if not PHOTOS_DIR.is_dir():
        return []
    files = [p for p in PHOTOS_DIR.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS]
    return sorted(files, key=lambda p: p.name.lower())


def photo_by_index(photo_id: int) -> Path:
    photos = list_photos()
    if photo_id < 1 or photo_id > len(photos):
        abort(404)
    return photos[photo_id - 1]


@app.get("/")
def index():
    photos = [(i, p.name) for i, p in enumerate(list_photos(), start=1)]
    return render_template_string(GALLERY_HTML, photos=photos)


@app.get("/view/<int:photo_id>")
def view_photo(photo_id: int):
    photos = list_photos()
    if photo_id < 1 or photo_id > len(photos):
        abort(404)
    return render_template_string(
        VIEW_HTML,
        index=photo_id,
        total=len(photos),
        filename=photos[photo_id - 1].name,
        prev=photo_id - 1 if photo_id > 1 else None,
        next=photo_id + 1 if photo_id < len(photos) else None,
    )


@app.get("/photos/<path:filename>")
def original_photo(filename: str):
    path = PHOTOS_DIR / filename
    if not path.is_file() or path.parent.resolve() != PHOTOS_DIR.resolve():
        abort(404)
    return send_file(path)


@app.get("/<int:photo_id>")
def esp32_photo(photo_id: int):
    """
    ESP32 endpoint — direct JPEG, no HTML.
    Example: http://10.25.1.176:5000/1
    """
    path = photo_by_index(photo_id)
    data = esp32_jpeg_bytes(path)
    return send_file(
        io.BytesIO(data),
        mimetype="image/jpeg",
        download_name=f"{photo_id}.jpg",
        max_age=0,
    )


if __name__ == "__main__":
    PHOTOS_DIR.mkdir(exist_ok=True)
    print(f"Photos: {PHOTOS_DIR}")
    print(f"ESP32 JPEG: {ESP32_WIDTH}x{ESP32_HEIGHT} at http://0.0.0.0:5000/1 …")
    app.run(host="0.0.0.0", port=5000, debug=False)
