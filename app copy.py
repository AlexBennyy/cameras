import os
from flask import Flask, render_template, send_from_directory, abort

app = Flask(__name__)

PHOTOS_DIR = os.path.join(os.path.dirname(__file__), "photos")
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}


def get_photos():
    photos = []
    for filename in sorted(os.listdir(PHOTOS_DIR)):
        ext = os.path.splitext(filename)[1].lower()
        if ext in ALLOWED_EXTENSIONS:
            photos.append(filename)
    return photos


@app.route("/")
def index():
    photos = get_photos()
    return render_template("index.html", photos=photos)


@app.route("/<int:number>")
def photo_page(number):
    photos = get_photos()
    if not photos or number < 1 or number > len(photos):
        abort(404)
    return send_from_directory(PHOTOS_DIR, photos[number - 1])


@app.route("/photos/<filename>")
def photo(filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        abort(404)
    return send_from_directory(PHOTOS_DIR, filename)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
