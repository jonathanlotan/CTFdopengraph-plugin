"""apply_tags: rewriting the <head> of a finished page"""

from ..tags import apply_tags

THEMED = """<!DOCTYPE html>
<html>
<head>
  <title>Challenges | Site</title>
  <meta name="description" content="Search description">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Site">
  <meta property="og:title" content="Challenges | Site">
  <meta property="og:description" content="Old description">
  <meta property="og:url" content="https://site.test/challenges">
  <meta property="og:image" content="https://site.test/logo.png">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="Challenges | Site">
  <meta name="twitter:description" content="Old description">
  <meta name="twitter:image" content="https://site.test/logo.png">
</head>
<body><h1>Hello</h1></body>
</html>
"""

BARE = """<!DOCTYPE html>
<html>
<head>
  <title>Site</title>
</head>
<body><h1>Hello</h1></body>
</html>
"""

DEFAULTS = {"site_name": "Site", "url": "https://site.test/"}


def head(html):
    return html.split("</head>")[0]


def test_no_settings_returns_the_page_unchanged():
    assert apply_tags(THEMED, {}, DEFAULTS) == THEMED
    assert apply_tags(BARE, {"title": "", "description": None}, DEFAULTS) == BARE


def test_only_a_card_size_returns_the_page_unchanged():
    assert apply_tags(THEMED, {"card": "large"}, DEFAULTS) == THEMED


def test_title_replaces_existing_titles():
    out = apply_tags(THEMED, {"title": "Learn to hack"}, DEFAULTS)
    assert '<meta property="og:title" content="Learn to hack">' in out
    assert '<meta name="twitter:title" content="Learn to hack">' in out
    assert "Challenges | Site</title>" in out
    assert out.count("og:title") == 1
    assert out.count("twitter:title") == 1


def test_description_replaces_existing_descriptions():
    out = apply_tags(THEMED, {"description": "New text"}, DEFAULTS)
    assert '<meta property="og:description" content="New text">' in out
    assert '<meta name="twitter:description" content="New text">' in out
    assert out.count("og:description") == 1
    assert out.count("twitter:description") == 1
    assert "Old description" not in out


def test_search_description_tag_is_left_alone():
    out = apply_tags(THEMED, {"description": "New text"}, DEFAULTS)
    assert '<meta name="description" content="Search description">' in out


def test_blank_fields_keep_the_pages_own_tags():
    out = apply_tags(THEMED, {"title": "Learn to hack"}, DEFAULTS)
    assert '<meta property="og:description" content="Old description">' in out
    assert '<meta property="og:image" content="https://site.test/logo.png">' in out
    assert '<meta name="twitter:card" content="summary">' in out


def test_image_replaces_existing_images():
    out = apply_tags(THEMED, {"image": "https://cdn.test/card.png"}, DEFAULTS)
    assert '<meta property="og:image" content="https://cdn.test/card.png">' in out
    assert '<meta name="twitter:image" content="https://cdn.test/card.png">' in out
    assert "logo.png" not in out
    assert out.count('property="og:image"') == 1
    assert out.count('name="twitter:image"') == 1


def test_image_defaults_to_a_large_card():
    out = apply_tags(THEMED, {"image": "https://cdn.test/card.png"}, DEFAULTS)
    assert '<meta name="twitter:card" content="summary_large_image">' in out
    assert out.count("twitter:card") == 1


def test_small_card():
    out = apply_tags(
        THEMED, {"image": "https://cdn.test/card.png", "card": "small"}, DEFAULTS
    )
    assert '<meta name="twitter:card" content="summary">' in out
    assert out.count("twitter:card") == 1


def test_image_alt_text():
    out = apply_tags(
        THEMED,
        {"image": "https://cdn.test/card.png", "image_alt": "Our logo"},
        DEFAULTS,
    )
    assert '<meta property="og:image:alt" content="Our logo">' in out
    assert '<meta name="twitter:image:alt" content="Our logo">' in out


def test_image_alt_without_an_image_is_ignored():
    assert apply_tags(THEMED, {"image_alt": "Our logo"}, DEFAULTS) == THEMED


def test_stale_image_details_are_removed_with_the_image():
    page = THEMED.replace(
        '<meta name="twitter:card" content="summary">',
        '<meta property="og:image:width" content="64">\n'
        '  <meta property="og:image:alt" content="old alt">\n'
        '  <meta name="twitter:card" content="summary">',
    )
    out = apply_tags(page, {"image": "https://cdn.test/card.png"}, DEFAULTS)
    assert "og:image:width" not in out
    assert "old alt" not in out


def test_inserts_into_a_page_with_no_preview_tags():
    out = apply_tags(
        BARE,
        {
            "title": "Learn to hack",
            "description": "New text",
            "image": "https://cdn.test/card.png",
        },
        DEFAULTS,
    )
    h = head(out)
    assert '<meta property="og:title" content="Learn to hack">' in h
    assert '<meta property="og:description" content="New text">' in h
    assert '<meta property="og:image" content="https://cdn.test/card.png">' in h
    assert '<meta name="twitter:card" content="summary_large_image">' in h


def test_basics_are_added_when_the_page_has_none():
    out = apply_tags(BARE, {"title": "Learn to hack"}, DEFAULTS)
    h = head(out)
    assert '<meta property="og:type" content="website">' in h
    assert '<meta property="og:site_name" content="Site">' in h
    assert '<meta property="og:url" content="https://site.test/">' in h


def test_basics_are_not_duplicated():
    out = apply_tags(THEMED, {"title": "Learn to hack"}, DEFAULTS)
    assert out.count("og:type") == 1
    assert out.count("og:site_name") == 1
    assert out.count("og:url") == 1
    assert "https://site.test/challenges" in out


def test_basics_are_skipped_without_defaults():
    out = apply_tags(BARE, {"title": "Learn to hack"})
    assert "og:title" in out
    assert "og:site_name" not in out
    assert "og:url" not in out


def test_values_are_escaped():
    out = apply_tags(
        BARE,
        {"title": 'A "quoted" <b>title</b> & more', "description": "it's > fine"},
        DEFAULTS,
    )
    assert 'content="A &quot;quoted&quot; &lt;b&gt;title&lt;/b&gt; &amp; more"' in out
    assert "<b>title</b>" not in out
    assert 'content="it&#x27;s &gt; fine"' in out


def test_a_value_cannot_close_the_tag_and_inject_markup():
    out = apply_tags(BARE, {"title": '"><script>alert(1)</script>'}, DEFAULTS)
    assert "<script>" not in out


def test_line_breaks_are_collapsed():
    out = apply_tags(BARE, {"description": "line one\r\n\n  line two\t end"})
    assert 'content="line one line two end"' in out


def test_page_without_a_head_is_unchanged():
    fragment = "<p>just a fragment</p>"
    assert apply_tags(fragment, {"title": "Learn to hack"}, DEFAULTS) == fragment
    assert apply_tags("", {"title": "Learn to hack"}, DEFAULTS) == ""


def test_tags_in_the_body_are_untouched():
    page = BARE.replace(
        "<h1>Hello</h1>",
        '<pre><meta property="og:title" content="in the body"></pre>',
    )
    out = apply_tags(page, {"title": "Learn to hack"}, DEFAULTS)
    assert '<pre><meta property="og:title" content="in the body"></pre>' in out
    assert out.split("</head>")[1] == page.split("</head>")[1]


def test_everything_after_the_head_is_byte_identical():
    out = apply_tags(THEMED, {"title": "T", "description": "D"}, DEFAULTS)
    assert out.split("</head>", 1)[1] == THEMED.split("</head>", 1)[1]


def test_matches_other_ways_of_writing_a_meta_tag():
    page = BARE.replace(
        "<title>Site</title>",
        "<title>Site</title>\n"
        "  <META content='Old > title' PROPERTY='og:title' />\n"
        '  <meta name=twitter:title content="Old title"/>\n'
        '  <meta\n    property="OG:Description"\n    content="Old description">',
    )
    out = apply_tags(page, {"title": "New", "description": "New d"}, DEFAULTS)
    assert "Old > title" not in out
    assert "Old title" not in out
    assert "Old description" not in out
    assert out.count('content="New"') == 2


def test_uppercase_closing_head_tag():
    page = BARE.replace("</head>", "</HEAD>")
    out = apply_tags(page, {"title": "Learn to hack"}, DEFAULTS)
    assert 'content="Learn to hack"' in out.split("</HEAD>")[0]


def test_unrelated_meta_tags_survive():
    page = BARE.replace(
        "<title>Site</title>",
        '<title>Site</title>\n  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width">\n'
        '  <meta property="og:locale" content="en_US">',
    )
    out = apply_tags(
        page, {"title": "T", "image": "https://cdn.test/card.png"}, DEFAULTS
    )
    assert '<meta charset="utf-8">' in out
    assert '<meta name="viewport" content="width=device-width">' in out
    assert '<meta property="og:locale" content="en_US">' in out


def test_only_the_replaced_lines_change_in_the_head():
    page = THEMED.replace(
        "  <title>Challenges | Site</title>\n",
        "  <title>Challenges | Site</title>\n\n  <script>var a = 1;</script>\n\n",
    )
    out = apply_tags(page, {"title": "New"}, DEFAULTS)
    kept = [
        line
        for line in page.split("</head>")[0].splitlines(keepends=True)
        if "og:title" not in line and "twitter:title" not in line
    ]
    left = [
        line
        for line in out.split("</head>")[0].splitlines(keepends=True)
        if 'content="New"' not in line
    ]
    assert left == kept


def test_two_tags_on_one_line():
    page = BARE.replace(
        "<title>Site</title>",
        '<title>Site</title><meta property="og:title" content="Old">'
        '<meta property="og:locale" content="en_US">',
    )
    out = apply_tags(page, {"title": "New"}, DEFAULTS)
    assert "<title>Site</title>" in out
    assert '<meta property="og:locale" content="en_US">' in out
    assert 'content="Old"' not in out
    assert out.count('content="New"') == 2


# Some apps only read the first part of a page, and a theme can put a lot of
# styling in its head, so the tags must not end up at the bottom of it.
BULK = "  <style>" + "a{color:red}" * 2000 + "</style>\n"


def test_new_tags_go_where_the_themes_preview_tags_were():
    page = THEMED.replace("</head>", BULK + "</head>")
    out = apply_tags(
        page, {"title": "New", "image": "https://cdn.test/c.png"}, DEFAULTS
    )
    assert out.index('content="New"') < out.index("<style>")
    assert out.index("https://cdn.test/c.png") < out.index("<style>")
    assert out.index("<title>") < out.index('content="New"')
    assert '\n  <meta property="og:title" content="New">\n' in out


def test_new_tags_go_after_the_charset_on_a_page_with_no_preview_tags():
    page = BARE.replace(
        "  <title>Site</title>\n",
        '  <meta charset="utf-8">\n  <title>Site</title>\n' + BULK,
    )
    out = apply_tags(page, {"title": "New"}, DEFAULTS)
    assert out.index('charset="utf-8"') < out.index('content="New"')
    assert out.index('content="New"') < out.index("<title>")
    assert '<meta charset="utf-8">\n  <meta property="og:type"' in out


def test_new_tags_go_first_in_a_head_with_no_charset():
    page = BARE.replace("  <title>Site</title>\n", "  <title>Site</title>\n" + BULK)
    out = apply_tags(page, {"title": "New"})
    assert out.index("<head>") < out.index('content="New"') < out.index("<title>")
    assert out.startswith("<!DOCTYPE html>\n<html>\n<head>\n  <meta property")


def test_head_tag_with_attributes_and_everything_on_one_line():
    page = (
        '<html><HEAD lang="en"><title>Site</title>'
        + BULK.strip()
        + "</HEAD><body></body></html>"
    )
    out = apply_tags(page, {"title": "New"})
    assert out.index('lang="en">') < out.index('content="New"') < out.index("<title>")
    assert out.endswith("</HEAD><body></body></html>")


def test_closing_head_without_an_opening_one():
    page = "<title>Site</title>\n</head><body></body>"
    out = apply_tags(page, {"title": "New"})
    assert out.index('content="New"') < out.index("</head>")
    assert out.endswith("</head><body></body>")
