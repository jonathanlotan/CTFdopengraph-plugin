"""Link Preview: choose the card that apps show for a link to your CTFd site.

When a link is pasted into a chat app or a social network, the app reads a
handful of ``<meta>`` tags (Open Graph and Twitter Card tags) from the page to
build a preview card. This plugin lets an admin set the title, description and
image of that card from the admin panel, on any theme.
"""

import mimetypes

from botocore.exceptions import ClientError
from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from werkzeug.utils import safe_join

from CTFd.plugins import register_admin_plugin_menu_bar
from CTFd.utils import get_config
from CTFd.utils.decorators import admins_only
from CTFd.utils.uploads import get_uploader
from CTFd.utils.uploads.uploaders import FilesystemUploader

from . import settings
from .settings import ImageError
from .tags import apply_tags

ADMIN_ROUTE = "/admin/opengraph"

# Send this header with the value "original" to get a page as the theme made
# it, without the card applied.
ORIGINAL_HEADER = "X-Link-Preview"

# Pages under these are never shown as link previews, or (the share pages)
# already describe themselves.
SKIPPED_PREFIXES = ("/admin", "/api")
SKIPPED_BLUEPRINTS = ("social",)


def _is_skipped_path():
    """Whether this request is for an admin or API address

    CTFd puts the folder a site is installed under (if any) at the front of
    ``request.path``, so that is taken off again before comparing.
    """
    path, root = request.path, request.script_root
    if root and path.startswith(root):
        path = path[len(root) :]
    return any(path == p or path.startswith(p + "/") for p in SKIPPED_PREFIXES)


def _page_address():
    """The full address of the page being served

    Not ``request.base_url``: that adds the install folder a second time,
    because CTFd has already put it into ``request.path``.
    """
    return request.host_url.rstrip("/") + request.path


def _admin_page(error=None):
    current = settings.get_settings()
    image = current["image"]
    return render_template(
        "opengraph_admin.html",
        s=current,
        image_url=settings.image_url(image) or "",
        image_is_link=image.startswith(("http://", "https://")),
        host=request.host,
        preview={
            # What the card shows for a field left empty, until the page has
            # looked up what the home page really carries. Only the site name
            # is a safe guess: whether there is a description or an image of
            # its own depends on the theme.
            "fallback": {
                "title": str(get_config("ctf_name") or ""),
                "description": "",
                "image": "",
            },
            "home": request.script_root + "/",
            "original_header": ORIGINAL_HEADER,
            "image": settings.image_url(image) or "",
        },
        limits=settings.LIMITS,
        error=error,
        saved=error is None and request.args.get("saved") == "1",
    )


def _save_image(form, files):
    """Apply the image part of the form. Raises ImageError with a message."""
    current = settings.get_settings()["image"]
    current_is_link = current.startswith(("http://", "https://"))
    file = files.get("image_file")
    link = (form.get("image_url") or "").strip()

    if form.get("remove_image"):
        settings.remove_image()
    elif file is not None and file.filename:
        settings.set_image_upload(file)
    elif link:
        if link != current:
            settings.set_image_url(link)
    elif current_is_link:
        # The link box was emptied: that is how a linked image is removed.
        settings.remove_image()


def load(app):
    blueprint = Blueprint("opengraph", __name__, template_folder="templates")

    @blueprint.route(ADMIN_ROUTE, methods=["GET", "POST"])
    @admins_only
    def admin():
        if request.method == "GET":
            return _admin_page()

        settings.save_settings(request.form)
        try:
            _save_image(request.form, request.files)
        except ImageError as error:
            return _admin_page(error=str(error))
        return redirect(url_for("opengraph.admin", saved=1))

    @blueprint.route("/opengraph/image/<path:path>")
    def image(path):
        """Serve the uploaded card image, and nothing else

        CTFd's own /files/ route sends every file as a download. Preview
        crawlers are happier with a plain image, so the current card image
        gets an address of its own that shows it inline.
        """
        current = settings.get_settings()["image"]
        if (
            not current
            or path != current
            or current.startswith(("http://", "https://"))
        ):
            abort(404)
        uploader = get_uploader()
        try:
            if isinstance(uploader, FilesystemUploader):
                location = safe_join(uploader.base_path, path)
                if location is None:
                    abort(404)
                return send_file(location, max_age=3600)
            # Other stores (S3) hand out download links, typed as generic
            # files. Fetch the bytes and send them as the picture they are.
            return send_file(
                uploader.open(path),
                mimetype=mimetypes.guess_type(path)[0] or "application/octet-stream",
                max_age=3600,
            )
        except (OSError, ClientError):
            abort(404)

    app.register_blueprint(blueprint)
    register_admin_plugin_menu_bar("Link Preview", ADMIN_ROUTE)

    @app.after_request
    def add_link_preview(response):
        # Whatever goes wrong here, the visitor must still get their page.
        try:
            if (
                response.status_code != 200
                or response.mimetype != "text/html"
                or response.direct_passthrough
                or response.is_streamed
                or request.method != "GET"
                # Compressed (or otherwise encoded) by something that ran
                # first: there is no text here to rewrite.
                or response.headers.get("Content-Encoding")
                # The admin page asks for pages this way to show what the
                # theme provides by itself.
                or request.headers.get(ORIGINAL_HEADER) == "original"
                or _is_skipped_path()
                or request.blueprint in SKIPPED_BLUEPRINTS
            ):
                return response

            current = settings.resolved_settings()
            if not (current["title"] or current["description"] or current["image"]):
                return response

            html = response.get_data(as_text=True)
            defaults = {
                "site_name": str(get_config("ctf_name") or ""),
                "url": _page_address(),
            }
            rewritten = apply_tags(html, current, defaults)
            if rewritten != html:
                response.set_data(rewritten)
        except Exception:
            current_app.logger.exception(
                "Link Preview could not rewrite %s", request.path
            )
        return response
