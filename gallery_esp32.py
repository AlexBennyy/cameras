"""
Photo gallery server — resize on demand and serve RGB565 frames to the ESP32.

Drop photos into server/photos/. The ESP32 fetches:
  GET http://HOST:5000/1 … /N  →  320×172 RGB565 raw bytes (110,080 B)

Browser gallery uses /photos/… originals. Optional JPEG preview: /preview/N
  GET /count  →  number of photos (plain text)
"""

from __future__ import annotations

import io
import time
from pathlib import Path
from threading import Lock

from flask import Flask, abort, jsonify, render_template_string, request, send_file

from esp32_image import ESP32_HEIGHT, ESP32_WIDTH, esp32_jpeg_bytes, esp32_rgb565_bytes

PHOTOS_DIR = Path(__file__).resolve().parent / "photos"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

app = Flask(__name__)

# camera_id → {ip, name, last_seen (unix timestamp)}
_cameras: dict[str, dict] = {}
_cameras_lock = Lock()
CAMERA_ONLINE_THRESHOLD = 60  # seconds without a ping before considered offline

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
  <p>ESP32 slideshow: <code>/1</code> … <code>/{{ photos|length }}</code> (320×172 RGB565)</p>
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
  <p><a href="/">Gallery</a> · ESP32: <a href="/{{ index }}">/{{ index }}</a> (RGB565)</p>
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


@app.get("/count")
def photo_count():
    """Return the number of photos as plain text (for ESP32 slideshow)."""
    return str(len(list_photos())), 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.get("/preview/<int:photo_id>")
def esp32_jpeg_preview(photo_id: int):
    """Optional JPEG preview (not used by ESP32 firmware)."""
    path = photo_by_index(photo_id)
    data = esp32_jpeg_bytes(path)
    return send_file(
        io.BytesIO(data),
        mimetype="image/jpeg",
        download_name=f"{photo_id}.jpg",
        max_age=0,
    )


@app.get("/<int:photo_id>")
def esp32_photo(photo_id: int):
    """
    ESP32 endpoint — direct RGB565 frame, no HTML.
    Example: http://10.25.1.176:5000/1
    """
    path = photo_by_index(photo_id)
    data = esp32_rgb565_bytes(path)
    return send_file(
        io.BytesIO(data),
        mimetype="application/octet-stream",
        download_name=f"{photo_id}.rgb565",
        max_age=0,
    )


CAMERAS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="refresh" content="10">
  <title>Connected Cameras</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 1rem; background: #111; color: #eee; }
    h1 { font-size: 1.25rem; }
    table { border-collapse: collapse; width: 100%; max-width: 700px; }
    th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid #333; }
    th { color: #aaa; font-weight: normal; font-size: 0.85rem; }
    .online { color: #4f4; }
    .offline { color: #f44; }
    .ip { font-family: monospace; }
    .hint { font-size: 0.8rem; color: #888; margin-top: 1.5rem; }
  </style>
</head>
<body>
  <h1>Connected Cameras</h1>
  <table>
    <thead><tr><th>ID</th><th>Name</th><th>IP</th><th>Status</th><th>Last seen</th></tr></thead>
    <tbody>
    {% for cam in cameras %}
      <tr>
        <td>{{ cam.id }}</td>
        <td>{{ cam.name }}</td>
        <td class="ip">{{ cam.ip }}</td>
        <td class="{{ 'online' if cam.online else 'offline' }}">{{ 'online' if cam.online else 'offline' }}</td>
        <td>{{ cam.ago }}s ago</td>
      </tr>
    {% else %}
      <tr><td colspan="5" style="color:#888">No cameras have registered yet.</td></tr>
    {% endfor %}
    </tbody>
  </table>
  <p class="hint">Cameras register via <code>GET /cameras/register?id=&lt;id&gt;&amp;name=&lt;name&gt;</code> — page auto-refreshes every 10 s.</p>
  <p class="hint"><a href="/cameras?format=json" style="color:#6cf">JSON</a> · <a href="/" style="color:#6cf">Photo gallery</a></p>
</body>
</html>
"""


def _camera_list(now: float) -> list[dict]:
    with _cameras_lock:
        result = []
        for cam_id, info in _cameras.items():
            ago = int(now - info["last_seen"])
            result.append({
                "id": cam_id,
                "name": info["name"],
                "ip": info["ip"],
                "online": ago <= CAMERA_ONLINE_THRESHOLD,
                "last_seen": info["last_seen"],
                "ago": ago,
            })
        return sorted(result, key=lambda c: c["last_seen"], reverse=True)


@app.get("/cameras/register")
def camera_register():
    """
    Camera calls this on boot and periodically as a heartbeat.
    GET /cameras/register?id=cam1&name=FrontDoor
    Returns plain-text "ok".
    """
    cam_id = request.args.get("id", "").strip()
    if not cam_id:
        abort(400, "Missing ?id=")
    name = request.args.get("name", cam_id).strip()
    ip = request.remote_addr
    with _cameras_lock:
        _cameras[cam_id] = {"ip": ip, "name": name, "last_seen": time.time()}
    return "ok", 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.get("/cameras")
def camera_list():
    """List all cameras that have registered. ?format=json for machine-readable output."""
    now = time.time()
    cams = _camera_list(now)
    if request.args.get("format") == "json":
        return jsonify([{k: v for k, v in c.items() if k != "ago"} for c in cams])
    return render_template_string(CAMERAS_HTML, cameras=cams)


if __name__ == "__main__":
    PHOTOS_DIR.mkdir(exist_ok=True)
    print(f"Photos:           {PHOTOS_DIR}")
    print(f"ESP32 RGB565:     {ESP32_WIDTH}x{ESP32_HEIGHT} ({ESP32_WIDTH * ESP32_HEIGHT * 2} B) at http://0.0.0.0:5000/1 …")
    print(f"Camera register:  GET http://0.0.0.0:5000/cameras/register?id=<id>&name=<name>")
    print(f"Camera list:      GET http://0.0.0.0:5000/cameras  (add ?format=json for JSON)")
    app.run(host="0.0.0.0", port=5000, debug=False)
