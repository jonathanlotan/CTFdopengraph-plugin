"""Store the link-preview settings and look after the uploaded image."""

import json
from urllib.parse import urlparse

from flask import url_for

from CTFd.models import Files
from CTFd.utils import get_config, set_config
from CTFd.utils.uploads import delete_file, upload_file

# Everything lives in one config row, as JSON. CTFd turns a config value of
# "123" into a number and "true" into a boolean when it reads it back, which
# would mangle a title that happens to look like either.
CONFIG_KEY = "opengraph_settings"

FIELDS = ("title", "description", "image", "image_alt", "card")
LIMITS = {"title": 200, "description": 500, "image_alt": 300}
CARD_SIZES = ("large", "small")

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_URL_LENGTH = 2000

# File extension -> the name it is stored under.
IMAGE_TYPES = {"png": "png", "jpg": "jpg", "jpeg": "jpg", "gif": "gif", "webp": "webp"}


class ImageError(ValueError):
    """The image could not be accepted; the message is safe to show the admin"""


def _is_url(value):
    return value.startswith(("http://", "https://"))


def _looks_like(kind, start):
    """Whether the first bytes of a file match the type its name claims"""
    if kind == "png":
        return start.startswith(b"\x89PNG\r\n\x1a\n")
    if kind == "jpg":
        return start.startswith(b"\xff\xd8\xff")
    if kind == "gif":
        return start.startswith((b"GIF87a", b"GIF89a"))
    if kind == "webp":
        return start[:4] == b"RIFF" and start[8:12] == b"WEBP"
    return False


def get_settings():
    """The stored settings, with every field present"""
    settings = {
        "title": "",
        "description": "",
        "image": "",
        "image_alt": "",
        "card": "large",
    }
    try:
        stored = json.loads(get_config(CONFIG_KEY) or "{}")
    except (TypeError, ValueError):
        stored = {}
    if isinstance(stored, dict):
        for field in FIELDS:
            if stored.get(field):
                settings[field] = str(stored[field])
    if settings["card"] not in CARD_SIZES:
        settings["card"] = "large"
    return settings


def _store(settings):
    set_config(CONFIG_KEY, json.dumps({field: settings[field] for field in FIELDS}))


def save_settings(form):
    """Save the text fields from a submitted form. The image is left as it is."""
    settings = get_settings()
    for field, limit in LIMITS.items():
        settings[field] = (form.get(field) or "").strip()[:limit]
    card = form.get("card") or "large"
    settings["card"] = card if card in CARD_SIZES else "large"
    _store(settings)


def image_url(value):
    """The absolute address of a stored image value, or None if there is none"""
    if not value:
        return None
    if _is_url(value):
        return value
    return url_for("opengraph.image", path=value, _external=True)


def resolved_settings():
    """The settings with the image as an absolute address, ready for apply_tags"""
    settings = get_settings()
    settings["image"] = image_url(settings["image"]) or ""
    return settings


def _set_image(value):
    settings = get_settings()
    old = settings["image"]
    settings["image"] = value
    _store(settings)
    if old and old != value and not _is_url(old):
        row = Files.query.filter_by(location=old).first()
        if row:
            delete_file(row.id)


def set_image_upload(file):
    """Store an uploaded image, replacing the current one"""
    filename = (getattr(file, "filename", "") or "").strip()
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    kind = IMAGE_TYPES.get(extension)
    if kind is None:
        raise ImageError("The image must be a PNG, JPEG, GIF or WebP file.")

    stream = file.stream
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    if size == 0:
        raise ImageError("That file is empty.")
    if size > MAX_IMAGE_BYTES:
        raise ImageError("The image is too big. It must be 5 MB or smaller.")
    start = stream.read(16)
    stream.seek(0)
    if not _looks_like(kind, start):
        raise ImageError(
            "That file is not a real %s image. Export it again as PNG or JPEG and retry."
            % extension.upper()
        )

    # A fixed, plain name: the original may have characters that do not
    # survive in a web address, and the random folder CTFd adds keeps each
    # upload at its own address.
    file.filename = "link-preview." + kind
    row = upload_file(file=file, type="standard")
    _set_image(row.location)


def set_image_url(url):
    """Use an image hosted elsewhere, replacing the current one"""
    url = (url or "").strip()
    parsed = urlparse(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or len(url) > MAX_URL_LENGTH
        or any(c.isspace() or c in "\"'<>" for c in url)
    ):
        raise ImageError(
            "The image link must be a full web address starting with https://"
        )
    _set_image(url)


def remove_image():
    """Stop using an image, and delete it if it was uploaded"""
    _set_image("")
