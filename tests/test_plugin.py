"""The plugin running inside CTFd: the admin page and the pages visitors get"""

import re
from io import BytesIO

import pytest

from CTFd.utils import set_config
from tests.helpers import (
    gen_challenge,
    gen_file,
    gen_solve,
    login_as_user,
    plugin_installed,
    register_user,
)

from .helpers import PNG, admin_client, ctfd, nonce, save, stored

THEMES = ["core"]
if plugin_installed("../themes/ctfd-modern-theme"):
    THEMES.append("ctfd-modern-theme")

FULL = {
    "title": "Learn to hack",
    "description": "Weekly challenges for everyone",
}


def home(app):
    with app.test_client() as client:
        r = client.get("/")
        assert r.status_code == 200
        return r.get_data(as_text=True)


# --- who may use the admin page ------------------------------------------


def test_anonymous_visitors_are_sent_to_log_in():
    with ctfd(in_request=False) as app:
        with app.test_client() as client:
            r = client.get("/admin/opengraph")
            assert r.status_code == 302
            assert "/login" in r.headers["Location"]


def test_anonymous_visitors_cannot_save():
    with ctfd(in_request=False) as app:
        with app.test_client() as client:
            client.get("/")
            r = save(client, **FULL)
            assert r.status_code == 302
            assert "/login" in r.headers["Location"]
        assert stored(app)["title"] == ""


def test_ordinary_players_cannot_open_or_save():
    with ctfd(in_request=False) as app:
        register_user(app)
        client = login_as_user(app)
        assert client.get("/admin/opengraph").status_code == 302
        assert save(client, **FULL).status_code == 302
        assert stored(app)["title"] == ""


def test_saving_needs_the_form_token():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        r = client.post("/admin/opengraph", data={"title": "Learn to hack"})
        assert r.status_code == 403
        assert stored(app)["title"] == ""


def test_admin_sees_the_page_and_a_menu_link():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        r = client.get("/admin/opengraph")
        assert r.status_code == 200
        page = r.get_data(as_text=True)
        assert "Link Preview" in page
        for field in ("title", "description", "image_file", "image_url", "card"):
            assert 'name="%s"' % field in page
        assert re.search(r'href="[^"]*/admin/opengraph"', page)


# --- saving ---------------------------------------------------------------


def test_admin_saves_and_is_sent_back_to_the_page():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        r = save(client, image_alt="Our logo", card="small", **FULL)
        assert r.status_code == 302
        assert "/admin/opengraph" in r.headers["Location"]
        saved = stored(app)
        assert saved["title"] == "Learn to hack"
        assert saved["description"] == "Weekly challenges for everyone"
        assert saved["image_alt"] == "Our logo"
        assert saved["card"] == "small"

        page = client.get(r.headers["Location"]).get_data(as_text=True)
        assert "Saved" in page
        assert 'value="Learn to hack"' in page
        assert "Weekly challenges for everyone</textarea>" in page


@pytest.mark.parametrize("theme", THEMES)
def test_saved_fields_appear_on_the_home_page(theme):
    with ctfd(in_request=False, ctf_theme=theme) as app:
        save(admin_client(app), image_url="https://cdn.test/card.png", **FULL)
        page = home(app)
        head = page.split("</head>")[0]
        assert '<meta property="og:title" content="Learn to hack">' in head
        assert (
            '<meta property="og:description" content="Weekly challenges for everyone">'
            in head
        )
        assert '<meta property="og:image" content="https://cdn.test/card.png">' in head
        assert '<meta name="twitter:card" content="summary_large_image">' in head
        for key in (
            "og:title",
            "og:description",
            'property="og:image"',
            "og:url",
            "og:site_name",
            "og:type",
            "twitter:card",
            "twitter:title",
            'name="twitter:image"',
        ):
            assert page.count(key) == 1, key


@pytest.mark.parametrize("theme", THEMES)
def test_other_visitor_pages_get_the_fields_too(theme):
    with ctfd(in_request=False, ctf_theme=theme) as app:
        save(admin_client(app), **FULL)
        with app.test_client() as client:
            for path in ("/login", "/scoreboard", "/users"):
                r = client.get(path)
                assert r.status_code == 200, path
                assert 'content="Learn to hack"' in r.get_data(as_text=True), path


def test_nothing_saved_means_pages_are_not_touched():
    with ctfd(in_request=False, ctf_theme="core") as app:
        page = home(app)
        assert "og:" not in page
        assert "twitter:" not in page


def test_clearing_the_fields_puts_pages_back():
    with ctfd(in_request=False, ctf_theme="core") as app:
        client = admin_client(app)
        save(client, **FULL)
        assert "og:title" in home(app)
        save(client)
        assert "og:" not in home(app)


@pytest.mark.parametrize("theme", THEMES)
def test_a_blank_field_keeps_what_the_theme_printed(theme):
    with ctfd(in_request=False, ctf_theme=theme, ctf_description="About us") as app:
        before = home(app)
        save(admin_client(app), title="Learn to hack")
        after = home(app)
        for key in ("og:description", 'property="og:image"', "twitter:card"):
            pattern = r"<meta[^>]*%s[^>]*>" % re.escape(key)
            if key == "twitter:card" and not re.findall(pattern, before):
                # A theme with no card type gets the plain one, so that apps
                # which insist on it still show a card.
                assert re.findall(pattern, after) == [
                    '<meta name="twitter:card" content="summary">'
                ]
                continue
            assert re.findall(pattern, after) == re.findall(pattern, before), key


def test_text_typed_by_the_admin_cannot_inject_markup():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, title='"><script>alert(1)</script>', description="<img src=x>")
        assert "<script>alert(1)</script>" not in home(app)
        assert "<img src=x>" not in home(app)
        admin_page = client.get("/admin/opengraph").get_data(as_text=True)
        assert "<script>alert(1)</script>" not in admin_page
        assert "<img src=x>" not in admin_page


# --- pages that must be left alone ------------------------------------------


def test_admin_pages_are_left_alone():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, **FULL)
        r = client.get("/admin/config")
        assert r.status_code == 200
        assert "og:title" not in r.get_data(as_text=True)


def test_api_answers_are_left_alone():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, **FULL)
        r = client.get("/api/v1/challenges", json="")
        assert r.status_code == 200
        assert r.get_json()["success"] is True
        assert "og:title" not in r.get_data(as_text=True)


def test_error_pages_are_left_alone():
    with ctfd(in_request=False, ctf_theme="core") as app:
        save(admin_client(app), **FULL)
        with app.test_client() as client:
            r = client.get("/this-page-does-not-exist")
            assert r.status_code == 404
            assert "Learn to hack" not in r.get_data(as_text=True)


def test_solve_share_pages_keep_their_own_card():
    with ctfd(in_request=False, ctf_theme="core") as app:
        with app.app_context():
            chal_id = gen_challenge(app.db).id
            register_user(app)
            gen_solve(app.db, user_id=2, challenge_id=chal_id)
            set_config("social_shares", True)
        save(admin_client(app), image_url="https://cdn.test/card.png", **FULL)

        client = login_as_user(app)
        r = client.post(
            "/api/v1/shares", json={"type": "solve", "user_id": 2, "challenge_id": 1}
        )
        url = r.get_json()["data"]["url"]
        with app.test_client() as anonymous:
            r = anonymous.get(url)
            assert r.status_code == 200
            page = r.get_data(as_text=True)
            assert "user has solved" in page
            assert "Learn to hack" not in page
            assert "https://cdn.test/card.png" not in page
            assert page.count("og:image") == 1


def test_file_downloads_are_left_alone():
    with ctfd(in_request=False) as app:
        save(admin_client(app), image_file=(BytesIO(PNG), "card.png"), **FULL)
        location = stored(app)["image"]
        with app.test_client() as client:
            r = client.get("/files/" + location)
            assert r.status_code == 200
            assert r.get_data() == PNG


def test_a_page_is_still_served_if_the_rewrite_fails(monkeypatch):
    import sys

    plugin = sys.modules[__name__.rsplit(".", 2)[0]]

    def explode(*args, **kwargs):
        raise RuntimeError("boom")

    with ctfd(in_request=False, ctf_theme="core") as app:
        save(admin_client(app), **FULL)
        monkeypatch.setattr(plugin, "apply_tags", explode)
        page = home(app)
        assert "</html>" in page
        assert "Learn to hack" not in page


def test_head_requests_still_work():
    with ctfd(in_request=False) as app:
        save(admin_client(app), **FULL)
        with app.test_client() as client:
            r = client.head("/")
            assert r.status_code == 200
            assert r.get_data() == b""


# --- the image --------------------------------------------------------------


def test_uploading_an_image_through_the_form():
    with ctfd(in_request=False, ctf_theme="core") as app:
        client = admin_client(app)
        r = save(client, image_file=(BytesIO(PNG), "my card.png"), image_alt="Logo")
        assert r.status_code == 302
        location = stored(app)["image"]
        assert location

        page = home(app)
        match = re.search(r'<meta property="og:image" content="([^"]+)">', page)
        assert match
        url = match.group(1)
        assert url.startswith("http://localhost/")
        assert url.endswith(location)
        assert '<meta property="og:image:alt" content="Logo">' in page

        with app.test_client() as anonymous:
            r = anonymous.get(url)
            assert r.status_code == 200
            assert r.mimetype == "image/png"
            assert r.get_data() == PNG
            assert "attachment" not in r.headers.get("Content-Disposition", "")

        admin_page = client.get("/admin/opengraph").get_data(as_text=True)
        assert location in admin_page


def test_the_image_address_only_serves_the_current_image():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, image_file=(BytesIO(PNG), "card.png"))
        location = stored(app)["image"]
        with app.app_context():
            chal = gen_challenge(app.db)
            gen_file(app.db, location="secretdir/flag.txt", challenge_id=chal.id)
        with app.test_client() as anonymous:
            assert anonymous.get("/opengraph/image/" + location).status_code == 200
            assert (
                anonymous.get("/opengraph/image/secretdir/flag.txt").status_code == 404
            )
            assert anonymous.get("/opengraph/image/nope/nope.png").status_code == 404
            assert anonymous.get("/opengraph/image/../../config.ini").status_code == 404
        save(client, remove_image="1")
        with app.test_client() as anonymous:
            assert anonymous.get("/opengraph/image/" + location).status_code == 404


def test_no_image_address_when_the_image_is_a_link():
    with ctfd(in_request=False) as app:
        save(admin_client(app), image_url="https://cdn.test/card.png")
        with app.test_client() as anonymous:
            r = anonymous.get("/opengraph/image/https://cdn.test/card.png")
            assert r.status_code == 404


def test_a_bad_upload_shows_a_message_and_keeps_the_rest():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, image_file=(BytesIO(PNG), "card.png"))
        keep = stored(app)["image"]
        r = save(client, image_file=(BytesIO(b"hello"), "notes.txt"), **FULL)
        assert r.status_code == 200
        page = r.get_data(as_text=True)
        assert "must be a PNG, JPEG, GIF or WebP file" in page
        assert 'value="Learn to hack"' in page
        saved = stored(app)
        assert saved["image"] == keep
        assert saved["title"] == "Learn to hack"


def test_a_bad_image_link_shows_a_message():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        r = save(client, image_url="javascript:alert(1)")
        assert r.status_code == 200
        assert "full web address" in r.get_data(as_text=True)
        assert stored(app)["image"] == ""


def test_removing_the_image_with_the_checkbox():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, image_file=(BytesIO(PNG), "card.png"))
        assert stored(app)["image"]
        save(client, remove_image="1")
        assert stored(app)["image"] == ""


def test_saving_again_without_choosing_a_file_keeps_the_upload():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, image_file=(BytesIO(PNG), "card.png"))
        keep = stored(app)["image"]
        assert keep
        save(client, image_file=(BytesIO(b""), ""), **FULL)
        assert stored(app)["image"] == keep


def test_image_link_through_the_form_and_clearing_it():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(client, image_url="https://cdn.test/card.png")
        assert stored(app)["image"] == "https://cdn.test/card.png"
        page = client.get("/admin/opengraph").get_data(as_text=True)
        assert 'value="https://cdn.test/card.png"' in page
        save(client, image_url="https://cdn.test/card.png")
        assert stored(app)["image"] == "https://cdn.test/card.png"
        save(client, image_url="")
        assert stored(app)["image"] == ""


def test_an_upload_wins_over_a_link_sent_with_it():
    with ctfd(in_request=False) as app:
        client = admin_client(app)
        save(
            client,
            image_file=(BytesIO(PNG), "card.png"),
            image_url="https://cdn.test/card.png",
        )
        assert stored(app)["image"].endswith("link-preview.png")


def test_site_under_a_sub_path():
    # Flask's test client would add the sub-path a second time on its own, so
    # each request states the plain server address, as a real browser would.
    at = {"base_url": "http://localhost/"}
    with ctfd(in_request=False, application_root="/ctf", ctf_theme="core") as app:
        with app.test_client() as client:
            client.get("/ctf/login", **at)
            data = {"name": "admin", "password": "password", "nonce": nonce(client)}
            client.post("/ctf/login", data=data, **at)
            r = client.post(
                "/ctf/admin/opengraph",
                data={
                    "title": "Learn to hack",
                    "card": "large",
                    "nonce": nonce(client),
                    "image_file": (BytesIO(PNG), "card.png"),
                },
                content_type="multipart/form-data",
                **at,
            )
            assert r.status_code == 302
            assert r.headers["Location"] == "/ctf/admin/opengraph?saved=1"
            r = client.get("/ctf/admin/config", **at)
            assert r.status_code == 200
            assert "og:title" not in r.get_data(as_text=True)
        location = stored(app)["image"]
        assert location
        with app.test_client() as anonymous:
            page = anonymous.get("/ctf/", **at).get_data(as_text=True)
            url = "http://localhost/ctf/opengraph/image/" + location
            assert '<meta property="og:image" content="%s">' % url in page
            assert '<meta property="og:url" content="http://localhost/ctf/">' in page
            r = anonymous.get("/ctf/opengraph/image/" + location, **at)
            assert r.status_code == 200
            assert r.get_data() == PNG


# --- found in review -------------------------------------------------------


def test_a_page_that_is_already_compressed_is_left_alone(caplog):
    import gzip

    from flask import request

    from .. import settings

    with ctfd(in_request=False, ctf_theme="core") as app:
        with app.app_context():
            settings.save_settings(FULL)

        def compress(response):
            if request.path == "/":
                response.set_data(gzip.compress(response.get_data()))
                response.headers["Content-Encoding"] = "gzip"
            return response

        # Added after the plugin's own hook, so it runs before it, the way a
        # compression extension would.
        app.after_request_funcs.setdefault(None, []).append(compress)

        with app.test_client() as client:
            r = client.get("/")
            assert r.status_code == 200
            page = gzip.decompress(r.get_data()).decode()
            assert "</html>" in page
            assert "Learn to hack" not in page
        assert "Link Preview could not rewrite" not in caplog.text


def test_the_page_can_be_asked_for_without_the_card():
    with ctfd(in_request=False, ctf_theme="core") as app:
        save(admin_client(app), **FULL)
        with app.test_client() as client:
            r = client.get("/", headers={"X-Link-Preview": "original"})
            assert r.status_code == 200
            assert "Learn to hack" not in r.get_data(as_text=True)
            assert "Learn to hack" in client.get("/").get_data(as_text=True)


def test_an_image_kept_in_s3_is_still_served_as_a_picture():
    import boto3
    from moto import mock_s3

    with mock_s3():
        boto3.resource("s3", region_name="us-east-1").create_bucket(Bucket="bucket")
        with ctfd(in_request=False, ctf_theme="core") as app:
            app.config["UPLOAD_PROVIDER"] = "s3"
            app.config["AWS_ACCESS_KEY_ID"] = "AKIAIOSFODNN7EXAMPLE"
            app.config["AWS_SECRET_ACCESS_KEY"] = (
                "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
            )
            app.config["AWS_S3_BUCKET"] = "bucket"
            app.config["AWS_S3_REGION"] = "us-east-1"
            try:
                save(admin_client(app), image_file=(BytesIO(PNG), "card.png"))
                location = stored(app)["image"]
                assert location
                with app.test_client() as anonymous:
                    r = anonymous.get("/opengraph/image/" + location)
                    assert r.status_code == 200
                    assert r.mimetype == "image/png"
                    assert r.get_data() == PNG
                    assert "attachment" not in r.headers.get("Content-Disposition", "")
                    assert "max-age" in r.headers.get("Cache-Control", "")
            finally:
                app.config["UPLOAD_PROVIDER"] = "filesystem"


def test_the_preview_does_not_promise_what_the_theme_will_not_print():
    import json

    with ctfd(in_request=False, ctf_theme="core", ctf_description="About us") as app:
        with app.app_context():
            set_config("ctf_logo", "abc/logo.png")
        page = admin_client(app).get("/admin/opengraph").get_data(as_text=True)
        data = json.loads(
            re.search(r'id="lp-data">(.*?)</script>', page, re.S).group(1)
        )
        # The stock theme prints no description and no image of its own, so the
        # page must not start from the site's description or logo. It looks up
        # what the home page really carries instead.
        assert data["fallback"] == {"title": "CTFd", "description": "", "image": ""}
        assert data["home"] == "/"
        assert data["original_header"] == "X-Link-Preview"
        assert "About us" not in page
        assert "abc/logo.png" not in page
