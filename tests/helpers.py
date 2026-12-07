"""Shared bits for the plugin's tests"""

import base64
import os
import shutil
from contextlib import contextmanager
from io import BytesIO

from werkzeug.datastructures import FileStorage

from CTFd.models import Files
from tests.helpers import create_ctfd, destroy_ctfd, login_as_user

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
def ctfd(in_request=True, **kwargs):
    """A CTFd app with plugins loaded, cleaned up afterwards

    With ``in_request`` the body runs inside a request, which the settings
    functions need to build addresses. Tests that drive the site through a
    test client turn it off so that their requests do not share one.

    Uploads land in CTFd's real upload folder, which other tests (and other
    test processes) share, so only the files this app's own database knows
    about are removed. A test that deletes a database row itself adds the
    location to ``app.uploaded`` so that its file is still cleaned up.
    """
    app = create_ctfd(enable_plugins=True, **kwargs)
    app.uploaded = set()
    try:
        if in_request:
            with app.test_request_context():
                yield app
        else:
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


def admin_client(app):
    return login_as_user(app, name="admin")


def nonce(client):
    with client.session_transaction() as sess:
        return sess.get("nonce")


def save(client, **fields):
    """Submit the admin form the way a browser would"""
    data = {
        "title": "",
        "description": "",
        "image_alt": "",
        "image_url": "",
        "card": "large",
        "nonce": nonce(client),
    }
    data.update(fields)
    return client.post(
        "/admin/opengraph", data=data, content_type="multipart/form-data"
    )


def stored(app):
    """The stored settings, read outside any request"""
    from .. import settings

    with app.app_context():
        return settings.get_settings()
