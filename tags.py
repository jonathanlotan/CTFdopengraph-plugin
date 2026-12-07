"""Rewrite the link-preview tags in the <head> of a finished HTML page.

This module knows nothing about Flask or CTFd: it takes a string and a dict
and returns a string, so it can be tested on its own.
"""

import re
from html import escape

# A whole <meta ...> tag, along with the indentation before it and the line
# break after it, so that removing a tag that sits on a line of its own removes
# the line too. Quoted attribute values may contain ">".
_META = re.compile(
    r"""(?P<indent>^[ \t]*)?(?P<tag><meta\b(?:[^>"']|"[^"]*"|'[^']*')*>)"""
    r"""(?P<eol>[ \t]*\r?\n)?""",
    re.IGNORECASE | re.MULTILINE,
)

# The property="..." / name="..." attribute that says which tag this is.
_KEY = re.compile(
    r"""\b(?:property|name)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""",
    re.IGNORECASE,
)

_HEAD_END = re.compile(r"</head\s*>", re.IGNORECASE)

CARDS = {"large": "summary_large_image", "small": "summary"}


def _clean(value):
    """Collapse whitespace so a value always fits on one attribute line"""
    return " ".join(str(value or "").split())


def _key_of(tag):
    match = _KEY.search(tag)
    if not match:
        return None
    key = (match.group(1) or match.group(2) or match.group(3) or "").lower()
    # An unquoted value directly before a self-closing "/>" picks up the slash.
    return key.rstrip("/")


def _meta(attr, key, value):
    return f'<meta {attr}="{key}" content="{escape(value, quote=True)}">'


def apply_tags(html, settings, defaults=None):
    """Return ``html`` with its link-preview tags set from ``settings``

    ``settings`` may hold ``title``, ``description``, ``image`` (an absolute
    URL), ``image_alt`` and ``card`` ("large" or "small"). A field that is
    missing or empty is left exactly as the page had it.

    ``defaults`` may hold ``site_name`` and ``url``. They are only used to add
    ``og:site_name`` / ``og:url`` (and ``og:type``) to a page that has none.

    The page is returned unchanged when there is nothing to set or when it has
    no ``</head>`` to work inside.
    """
    title = _clean(settings.get("title"))
    description = _clean(settings.get("description"))
    image = _clean(settings.get("image"))
    image_alt = _clean(settings.get("image_alt"))
    card = CARDS.get(settings.get("card") or "large", CARDS["large"])

    if not (title or description or image):
        return html

    head_end = _HEAD_END.search(html or "")
    if not head_end:
        return html

    head, rest = html[: head_end.start()], html[head_end.start() :]

    replaced = set()
    new_tags = []
    if title:
        replaced.update({"og:title", "twitter:title"})
        new_tags.append(_meta("property", "og:title", title))
        new_tags.append(_meta("name", "twitter:title", title))
    if description:
        replaced.update({"og:description", "twitter:description"})
        new_tags.append(_meta("property", "og:description", description))
        new_tags.append(_meta("name", "twitter:description", description))
    if image:
        replaced.update({"og:image", "twitter:image", "twitter:card"})
        new_tags.append(_meta("property", "og:image", image))
        if image_alt:
            new_tags.append(_meta("property", "og:image:alt", image_alt))
        new_tags.append(_meta("name", "twitter:card", card))
        new_tags.append(_meta("name", "twitter:image", image))
        if image_alt:
            new_tags.append(_meta("name", "twitter:image:alt", image_alt))

    def is_replaced(key):
        if key in replaced:
            return True
        # Width, height, alt text and so on describe the image being replaced.
        return bool(image) and key.startswith(("og:image:", "twitter:image:"))

    present = set()

    def drop_replaced(match):
        key = _key_of(match.group("tag"))
        if key is None or not is_replaced(key):
            if key is not None:
                present.add(key)
            return match.group(0)
        indent, eol = match.group("indent"), match.group("eol")
        if indent is not None and eol is not None:
            return ""  # the tag had the line to itself
        return (indent or "") + (eol or "")

    head = _META.sub(drop_replaced, head)

    defaults = defaults or {}
    basics = []
    if "og:type" not in present and (defaults.get("site_name") or defaults.get("url")):
        basics.append(_meta("property", "og:type", "website"))
    if "og:site_name" not in present and _clean(defaults.get("site_name")):
        basics.append(_meta("property", "og:site_name", _clean(defaults["site_name"])))
    if "og:url" not in present and _clean(defaults.get("url")):
        basics.append(_meta("property", "og:url", _clean(defaults["url"])))

    block = "".join(f"  {tag}\n" for tag in basics + new_tags)
    if not head.endswith("\n"):
        block = "\n" + block
    return head + block + rest
