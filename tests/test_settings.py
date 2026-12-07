"""settings: storing the fields and looking after the image"""

import os

import pytest

from CTFd.models import Files

from .. import settings
from ..settings import ImageError
from .helpers import GIF, JPEG, PNG, WEBP, ctfd, stored_path, upload


def test_nothing_is_set_on_a_fresh_site():
    with ctfd():
        assert settings.get_settings() == {
            "title": "",
            "description": "",
            "image": "",
            "image_alt": "",
            "card": "large",
        }


def test_text_fields_round_trip():
    with ctfd():
        settings.save_settings(
            {
                "title": "  Learn to hack  ",
                "description": "Weekly challenges\nfor everyone",
                "image_alt": "Our logo",
                "card": "small",
            }
        )
        saved = settings.get_settings()
        assert saved["title"] == "Learn to hack"
        assert saved["description"] == "Weekly challenges\nfor everyone"
        assert saved["image_alt"] == "Our logo"
        assert saved["card"] == "small"


def test_missing_fields_are_cleared():
    with ctfd():
        settings.save_settings({"title": "Learn to hack"})
        settings.save_settings({})
        assert settings.get_settings()["title"] == ""


def test_saving_text_does_not_touch_the_image():
    with ctfd():
        settings.set_image_url("https://cdn.test/card.png")
        settings.save_settings({"title": "Learn to hack"})
        assert settings.get_settings()["image"] == "https://cdn.test/card.png"


def test_long_text_is_cut_to_the_limits():
    with ctfd():
        settings.save_settings(
            {"title": "t" * 999, "description": "d" * 999, "image_alt": "a" * 999}
        )
        saved = settings.get_settings()
        assert len(saved["title"]) == 200
        assert len(saved["description"]) == 500
        assert len(saved["image_alt"]) == 300


def test_unknown_card_size_becomes_large():
    with ctfd():
        settings.save_settings({"card": "enormous"})
        assert settings.get_settings()["card"] == "large"


def test_image_url_is_stored_as_given():
    with ctfd():
        settings.set_image_url("  https://cdn.test/card.png ")
        assert settings.get_settings()["image"] == "https://cdn.test/card.png"
        assert settings.image_url("https://cdn.test/card.png") == (
            "https://cdn.test/card.png"
        )


@pytest.mark.parametrize(
    "bad",
    [
        "javascript:alert(1)",
        "/relative/card.png",
        "cdn.test/card.png",
        "ftp://cdn.test/card.png",
        "data:image/png;base64,AAAA",
        "https://",
        "",
        'https://cdn.test/a b"c.png',
    ],
)
def test_bad_image_urls_are_refused(bad):
    with ctfd():
        settings.set_image_url("https://cdn.test/keep.png")
        with pytest.raises(ImageError):
            settings.set_image_url(bad)
        assert settings.get_settings()["image"] == "https://cdn.test/keep.png"


@pytest.mark.parametrize(
    "data,filename",
    [
        (PNG, "card.png"),
        (JPEG, "card.jpg"),
        (JPEG, "CARD.JPEG"),
        (GIF, "c.gif"),
        (WEBP, "c.webp"),
    ],
)
def test_upload_stores_the_file(data, filename):
    with ctfd() as app:
        settings.set_image_upload(upload(data, filename))
        location = settings.get_settings()["image"]
        assert location and not location.startswith("http")
        assert os.path.isfile(stored_path(app, location))
        assert Files.query.filter_by(location=location).count() == 1


def test_uploaded_image_has_an_absolute_url():
    with ctfd():
        settings.set_image_upload(upload())
        location = settings.get_settings()["image"]
        url = settings.image_url(location)
        assert url.startswith("http://localhost/")
        assert url.endswith("/" + location)
        assert settings.resolved_settings()["image"] == url


def test_uploaded_image_url_on_a_site_under_a_sub_path():
    with ctfd(application_root="/ctf"):
        settings.set_image_upload(upload())
        location = settings.get_settings()["image"]
        assert settings.image_url(location).startswith("http://localhost/ctf/")


def test_image_url_of_nothing_is_nothing():
    with ctfd():
        assert settings.image_url("") is None
        assert settings.image_url(None) is None
        assert settings.resolved_settings()["image"] == ""


def test_a_new_upload_deletes_the_old_file():
    with ctfd() as app:
        settings.set_image_upload(upload(PNG, "first.png"))
        first = settings.get_settings()["image"]
        settings.set_image_upload(upload(PNG, "second.png"))
        second = settings.get_settings()["image"]
        assert first != second
        assert not os.path.exists(stored_path(app, first))
        assert Files.query.filter_by(location=first).count() == 0
        assert os.path.isfile(stored_path(app, second))


def test_switching_to_a_url_deletes_the_uploaded_file():
    with ctfd() as app:
        settings.set_image_upload(upload())
        location = settings.get_settings()["image"]
        settings.set_image_url("https://cdn.test/card.png")
        assert not os.path.exists(stored_path(app, location))
        assert Files.query.filter_by(location=location).count() == 0


def test_remove_image_clears_and_deletes():
    with ctfd() as app:
        settings.set_image_upload(upload())
        location = settings.get_settings()["image"]
        settings.remove_image()
        assert settings.get_settings()["image"] == ""
        assert not os.path.exists(stored_path(app, location))
        assert Files.query.filter_by(location=location).count() == 0


def test_remove_image_when_there_is_none():
    with ctfd():
        settings.remove_image()
        assert settings.get_settings()["image"] == ""


def test_remove_image_whose_file_is_already_gone():
    with ctfd() as app:
        settings.set_image_upload(upload())
        location = settings.get_settings()["image"]
        app.uploaded.add(location)
        Files.query.filter_by(location=location).delete()
        app.db.session.commit()
        settings.remove_image()
        assert settings.get_settings()["image"] == ""


@pytest.mark.parametrize(
    "data,filename",
    [
        (b"hello", "notes.txt"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "card.svg"),
        (b"hello, I am not a picture", "card.png"),
        (PNG, "card"),
        (PNG, ""),
        (b"", "card.png"),
        (PNG, "card.png.exe"),
    ],
)
def test_files_that_are_not_images_are_refused(data, filename):
    with ctfd() as app:
        settings.set_image_upload(upload(PNG, "keep.png"))
        keep = settings.get_settings()["image"]
        with pytest.raises(ImageError):
            settings.set_image_upload(upload(data, filename))
        assert settings.get_settings()["image"] == keep
        assert os.path.isfile(stored_path(app, keep))
        assert Files.query.count() == 1


def test_oversized_image_is_refused():
    with ctfd():
        big = PNG + b"\x00" * (5 * 1024 * 1024)
        with pytest.raises(ImageError) as error:
            settings.set_image_upload(upload(big, "big.png"))
        assert "5 MB" in str(error.value)
        assert settings.get_settings()["image"] == ""


def test_image_exactly_at_the_limit_is_accepted():
    with ctfd():
        data = PNG + b"\x00" * (5 * 1024 * 1024 - len(PNG))
        settings.set_image_upload(upload(data, "edge.png"))
        assert settings.get_settings()["image"]


def test_a_filename_with_odd_characters_is_stored_safely():
    with ctfd() as app:
        settings.set_image_upload(upload(PNG, "../../my card (final) ✓.png"))
        location = settings.get_settings()["image"]
        assert ".." not in location
        assert len(location.split("/")) == 2
        assert os.path.isfile(stored_path(app, location))


@pytest.mark.parametrize("value", ["123", "true", "False", "0"])
def test_text_that_looks_like_a_number_or_a_switch_stays_text(value):
    with ctfd():
        settings.save_settings({"title": value, "description": value})
        saved = settings.get_settings()
        assert saved["title"] == value
        assert saved["description"] == value


def test_damaged_stored_settings_read_as_empty():
    from CTFd.utils import set_config

    with ctfd():
        set_config(settings.CONFIG_KEY, "{not json")
        assert settings.get_settings()["title"] == ""
        set_config(settings.CONFIG_KEY, '["a", "list"]')
        assert settings.get_settings()["card"] == "large"
        set_config(settings.CONFIG_KEY, '{"title": 5, "card": "huge"}')
        assert settings.get_settings()["title"] == "5"
        assert settings.get_settings()["card"] == "large"
