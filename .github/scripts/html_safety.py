"""
HTML safety helpers for the CoMPhy documentation generator.

Every piece of HTML derived from repository content (README, Markdown,
source files, docstrings, literate-C output, nbconvert output) is untrusted:
it is published on GitHub Pages under the comphy-lab.org origin. This module
is the single sanitising path for that content. Generator-owned markup
(the page template, search, theme and iframe-loader scripts) never passes
through ``sanitize_html``; it is assembled around the sanitised body.

Rules
-----
- ``sanitize_html``: allowlist sanitiser (nh3 / ammonia). Keeps the markup
  Pandoc, Pygments and nbconvert emit for prose, maths spans, highlighted
  code, tables, images and heading anchors. Drops ``<script>``, ``<style>``,
  ``<iframe>``, ``<object>``, ``<embed>``, forms, every ``on*`` attribute and
  any URL scheme outside http/https/mailto (relative URLs are kept).
  ``data:`` is accepted only on ``<img src>`` for raster/SVG image types and
  only when ``allow_data_images`` is set (notebook plot output). URL schemes are
  classified after browser-equivalent whitespace/control stripping.
- ``escape_html``: escape text or an attribute value (quote=True).
- ``script_json``: serialise a value for an inline ``<script>`` block.
"""
from __future__ import annotations

import html
import json
import re

import nh3

try:  # Fail closed on a reused venv with an older nh3 (see requirements.txt).
    from importlib.metadata import version as _dist_version
    _NH3_VERSION = tuple(int(x) for x in re.findall(r"\d+", _dist_version("nh3"))[:3])
except Exception:  # pragma: no cover - metadata unavailable
    _NH3_VERSION = None
if _NH3_VERSION is not None and _NH3_VERSION < (0, 3, 7):
    raise ImportError(
        "nh3>=0.3.7 is required (older releases leave '<' unescaped inside "
        "attribute values); run: pip install -U -r .github/scripts/requirements.txt"
    )

ALLOWED_TAGS = frozenset({
    "a", "abbr", "b", "blockquote", "br", "caption", "cite", "code", "col",
    "colgroup", "dd", "del", "details", "dfn", "div", "dl", "dt", "em",
    "figcaption", "figure", "h1", "h2", "h3", "h4", "h5", "h6", "header",
    "hr", "i", "img", "ins", "kbd", "li", "mark", "nav", "ol", "p", "pre",
    "q", "s", "samp", "section", "small", "span", "strong", "sub",
    "summary", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr",
    "u", "ul", "var",
})

# Removed together with their content (not just the tag).
CLEAN_CONTENT_TAGS = frozenset({
    "script", "style", "iframe", "object", "embed", "noscript", "template",
    "textarea", "select", "button", "form", "svg", "math",
    # Inline <svg> notebook plots are converted to data: images before
    # sanitising (see generate_docs.inline_svg_to_img); stray ones are dropped.
})

GLOBAL_ATTRIBUTES = frozenset({
    "class", "id", "title", "lang", "dir", "role", "aria-hidden",
    "aria-label", "aria-describedby", "tabindex", "style",
})

TAG_ATTRIBUTES = {
    "*": set(GLOBAL_ATTRIBUTES),
    "a": {"href", "name"},
    "img": {"src", "alt", "width", "height", "align"},
    "td": {"colspan", "rowspan", "align"},
    "th": {"colspan", "rowspan", "align", "scope"},
    "col": {"span", "width"},
    "ol": {"start", "type", "reversed"},
    "li": {"value"},
    "details": {"open"},
    "div": {"align"},
    "p": {"align"},
    "h1": {"align"}, "h2": {"align"}, "h3": {"align"},
    "blockquote": {"cite"},
    "q": {"cite"},
    "del": {"cite", "datetime"},
    "ins": {"cite", "datetime"},
}

URL_SCHEMES = frozenset({"http", "https", "mailto"})

# Pandoc emits inline style only for table geometry and alignment.
STYLE_PROPERTIES = frozenset({"text-align", "width", "vertical-align"})

_DATA_IMAGE = re.compile(
    r"^data:image/(png|jpeg|jpg|gif|webp|svg\+xml);base64,[A-Za-z0-9+/=\s]+$",
    re.IGNORECASE,
)
_URL_ATTRIBUTES = frozenset({"href", "src", "cite"})
# Browsers drop ASCII tab/newline anywhere in a URL and trim C0 controls and
# spaces at the ends before reading the scheme.
_URL_IGNORED = re.compile(r"[\x00-\x20]")


def _attribute_filter(allow_data_images: bool):
    def _filter(tag: str, attribute: str, value: str):
        if attribute not in _URL_ATTRIBUTES:
            return value
        normalised = _URL_IGNORED.sub("", value).lower()
        if normalised.startswith("data:"):
            if allow_data_images and tag == "img" and attribute == "src" \
                    and _DATA_IMAGE.match(normalised):
                return value
            return None
        return value
    return _filter


def sanitize_html(fragment: str, *, allow_data_images: bool = False) -> str:
    """Return ``fragment`` reduced to the documentation allowlist."""
    if not fragment:
        return ""
    return nh3.clean(
        fragment,
        tags=set(ALLOWED_TAGS),
        clean_content_tags=set(CLEAN_CONTENT_TAGS),
        attributes={k: set(v) for k, v in TAG_ATTRIBUTES.items()},
        attribute_filter=_attribute_filter(allow_data_images),
        url_schemes=set(URL_SCHEMES | ({"data"} if allow_data_images else set())),
        filter_style_properties=set(STYLE_PROPERTIES),
        link_rel="noopener noreferrer",
        strip_comments=True,
    )


def escape_html(value) -> str:
    """Escape ``value`` for HTML text or a quoted attribute value."""
    return html.escape("" if value is None else str(value), quote=True)


def script_json(value) -> str:
    """Serialise ``value`` as a JS literal safe inside an inline ``<script>``."""
    return (
        json.dumps(value)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )
