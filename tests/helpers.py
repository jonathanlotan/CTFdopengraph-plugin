"""Shared bits for the plugin's tests"""

import base64
import os
import shutil
from contextlib import contextmanager
from io import BytesIO

from werkzeug.datastructures import FileStorage

from CTFd.models import Files
from tests.helpers import create_ctfd, destroy_ctfd

# A real 1x1 PNG.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
    "60e6kgAAAABJRU5ErkJggg=="
)
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


def upload(data=PNG, filename="card.png"):
    return FileStorage(stream=BytesIO(data), filename=filename)


@contextmanager
def ctfd(**kwargs):
    """A CTFd app with plugins loaded, inside a request, cleaned up afterwards

    Uploads land in CTFd's real upload folder, which other tests (and other
    test processes) share, so only the files this app's own database knows
    about are removed. A test that deletes a database row itself adds the
    location to ``app.uploaded`` so that its file is still cleaned up.
    """
    app = create_ctfd(enable_plugins=True, **kwargs)
    app.uploaded = set()
    try:
        with app.test_request_context():
            yield app
    finally:
        with app.app_context():
            app.uploaded.update(f.location for f in Files.query.all())
        for location in app.uploaded:
            shutil.rmtree(
                os.path.dirname(stored_path(app, location)), ignore_errors=True
            )
        destroy_ctfd(app)


def stored_path(app, location):
    return os.path.join(app.config["UPLOAD_FOLDER"], location)
