"""Rewrite the link-preview tags in the <head> of a finished HTML page.

This module knows nothing about Flask or CTFd: it takes a string and a dict
and returns a string, so it can be tested on its own.
"""

import re
from html import escape

# The things worth stopping at while walking through a head: a comment, an
# element whose contents are not markup, the end of the head, or a <meta> tag.
_TOKEN = re.compile(
    r"<!--|<(script|style|template)\b|</head\s*>|<meta\b", re.IGNORECASE
)
_CLOSERS = {
    name: re.compile(r"</%s\s*>" % name, re.IGNORECASE)
    for name in ("script", "style", "template")
}

# The rest of a tag after its name, up to the ">" that closes it. A quoted
# attribute value may itself contain ">".
_TAG_REST = re.compile(r"""(?:[^>"']|"[^"]*"|'[^']*')*>""")

# No real <meta> tag is anywhere near this long. Giving up on one that is
# keeps a broken page from taking a long time to scan.
_MAX_TAG = 16384

# One attribute of a tag: its name and, if it has one, its value.
_ATTRIBUTE = re.compile(
    r"""([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?"""
)

_HEAD_START = re.compile(r"<head\b[^>]*>[ \t]*\r?\n?", re.IGNORECASE)
_LINE_END = re.compile(r"[ \t]*\r?\n")

_PREVIEW = ("og:", "twitter:")

CARDS = {"large": "summary_large_image", "small": "summary"}


def _clean(value):
    """Collapse whitespace so a value always fits on one attribute line"""
    return " ".join(str(value or "").split())


def _meta(attr, key, value):
    return f'<meta {attr}="{key}" content="{escape(value, quote=True)}">'


def _scan(html):
    """Find the <meta> tags in the head, and where the head ends

    Returns ``(tags, head_end)`` where ``tags`` is a list of ``(start, end)``
    positions, or ``None`` if the head cannot be read with confidence: there
    is no ``</head>``, or a comment, script or tag is never closed. Tags that
    are only written inside a comment, a script or a style block are skipped.
    """
    tags = []
    position = 0
    while True:
        token = _TOKEN.search(html, position)
        if token is None:
            return None
        text = token.group(0).lower()
        if text == "<!--":
            end = html.find("-->", token.start() + 2)
            if end < 0:
                return None
            position = end + 3
        elif token.group(1):
            closer = _CLOSERS[token.group(1).lower()].search(html, token.end())
            if closer is None:
                return None
            position = closer.end()
        elif text.startswith("</head"):
            return tags, token.start()
        else:
            rest = _TAG_REST.match(html, token.end(), token.end() + _MAX_TAG)
            if rest is None:
                return None
            tags.append((token.start(), rest.end()))
            position = rest.end()


def _attributes(tag):
    """The attributes of a ``<meta ...>`` tag as (name, value) pairs"""
    for match in _ATTRIBUTE.finditer(tag, len("<meta")):
        quoted = match.group(2) if match.group(2) is not None else match.group(3)
        if quoted is not None:
            value = quoted
        else:
            # An unquoted value right before "/>" picks up the slash.
            value = (match.group(4) or "").rstrip("/")
        yield match.group(1).lower(), value


def _describe(tag):
    """What a <meta> tag is: ``(key, is_charset)``

    ``key`` is its ``property`` or ``name``, lower-cased. A tag that carries
    both (``name="image" property="og:image"``) is known by the preview one.
    """
    keys = []
    is_charset = False
    for name, value in _attributes(tag):
        if name in ("property", "name"):
            keys.append(value.lower())
        elif name == "charset":
            is_charset = True
    for key in keys:
        if key.startswith(_PREVIEW):
            return key, is_charset
    return (keys[0] if keys else None), is_charset


def _whole_line(html, start, end):
    """Widen a tag's position to its whole line, if it has the line to itself

    Returns ``(start, end, indent)``; ``indent`` is ``None`` when the tag
    shares its line with something else and the position is unchanged.
    """
    line_start = start
    while line_start > 0 and html[line_start - 1] in " \t":
        line_start -= 1
    line_end = _LINE_END.match(html, end)
    if (line_start == 0 or html[line_start - 1] == "\n") and line_end:
        return line_start, line_end.end(), html[line_start:start]
    return start, end, None


def apply_tags(html, settings, defaults=None):
    """Return ``html`` with its link-preview tags set from ``settings``

    ``settings`` may hold ``title``, ``description``, ``image`` (an absolute
    URL), ``image_alt`` and ``card`` ("large" or "small"). A field that is
    missing or empty is left exactly as the page had it.

    ``defaults`` may hold ``site_name`` and ``url``. They are only used to add
    ``og:site_name`` / ``og:url`` (and ``og:type``) to a page that has none.

    The page is returned unchanged when there is nothing to set, or when its
    head cannot be read with confidence (see ``_scan``).
    """
    title = _clean(settings.get("title"))
    description = _clean(settings.get("description"))
    image = _clean(settings.get("image"))
    image_alt = _clean(settings.get("image_alt"))
    card = CARDS.get(settings.get("card") or "large", CARDS["large"])

    if not (title or description or image):
        return html

    scanned = _scan(html or "")
    if scanned is None:
        return html
    tags, head_end = scanned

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

    # Walk the head once, copying it out without the tags being replaced, and
    # noting where the new ones go: where the page's first preview tag is (or
    # was). Some apps only read the start of a page, and a theme can carry a
    # lot of styling in its head, so the end of the head is the wrong place.
    present = set()
    pieces = []
    copied = 0
    slot = None
    indent = None
    after_charset = None
    for start, end in tags:
        key, is_charset = _describe(html[start:end])
        line_start, line_end, line_indent = _whole_line(html, start, end)
        if is_charset and after_charset is None:
            after_charset = line_end if line_indent is not None else end
        if key is None:
            continue
        if slot is None and key.startswith(_PREVIEW):
            pieces.append(html[copied:line_start])
            copied = line_start
            slot = len(pieces)
            pieces.append("")
            indent = line_indent
        if is_replaced(key):
            pieces.append(html[copied:line_start])
            copied = line_end
        else:
            present.add(key)

    if slot is None:
        # A page with no preview tags at all: put them near the top, after
        # the tag that declares the page's encoding if there is one.
        if after_charset is not None:
            cut = after_charset
        else:
            head_start = _HEAD_START.search(html, 0, head_end)
            cut = head_start.end() if head_start else head_end
        pieces.append(html[:cut])
        copied = cut
        slot = len(pieces)
        pieces.append("")

    defaults = defaults or {}
    basics = []
    if "og:type" not in present and (defaults.get("site_name") or defaults.get("url")):
        basics.append(_meta("property", "og:type", "website"))
    if "og:site_name" not in present and _clean(defaults.get("site_name")):
        basics.append(_meta("property", "og:site_name", _clean(defaults["site_name"])))
    if "og:url" not in present and _clean(defaults.get("url")):
        basics.append(_meta("property", "og:url", _clean(defaults["url"])))
    if not image and "twitter:card" not in present:
        # Without a card type some apps show no card at all.
        new_tags.append(_meta("name", "twitter:card", CARDS["small"]))

    block = "".join(
        "%s%s\n" % ("  " if indent is None else indent, tag)
        for tag in basics + new_tags
    )
    before = "".join(pieces[:slot])
    if before and not before.endswith("\n"):
        block = "\n" + block
    pieces[slot] = block
    return "".join(pieces) + html[copied:]
