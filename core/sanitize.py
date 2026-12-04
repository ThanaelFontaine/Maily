from __future__ import annotations
from typing import Callable
import nh3

_RESOURCE_ATTRS = {"src", "background", "poster", "srcset"}

# Inline CSS properties allowed (faithful rendering of mail) WITHOUT bringing
# back an attack surface: no position (breakout), no background/-image
# (url() = remote content / tracking), no behavior/expression.
_STYLE_PROPS = {
    "color", "background-color",
    "font", "font-size", "font-weight", "font-style", "font-family", "font-variant",
    "text-align", "text-decoration", "text-transform", "line-height", "letter-spacing",
    "padding", "padding-top", "padding-bottom", "padding-left", "padding-right",
    "margin", "margin-top", "margin-bottom", "margin-left", "margin-right",
    "border", "border-top", "border-bottom", "border-left", "border-right",
    "border-radius", "border-color", "border-width", "border-style", "border-collapse",
    "width", "max-width", "min-width", "height", "max-height", "min-height",
    "vertical-align", "white-space", "display",
}

# Allowed attributes = nh3 defaults + style + mail layout attributes.
_ATTRS = {tag: set(attrs) for tag, attrs in nh3.ALLOWED_ATTRIBUTES.items()}
_ATTRS.setdefault("*", set()).add("style")
_ATTRS.setdefault("img", set()).update({"src", "alt", "width", "height", "title"})
_ATTRS.setdefault("table", set()).update({"width", "cellpadding", "cellspacing", "border", "align", "bgcolor"})
_ATTRS.setdefault("td", set()).update({"width", "height", "align", "valign", "bgcolor", "colspan", "rowspan"})
_ATTRS.setdefault("th", set()).update({"width", "height", "align", "valign", "bgcolor", "colspan", "rowspan"})
_ATTRS.setdefault("tr", set()).update({"bgcolor", "align", "valign"})
_ATTRS.setdefault("font", set()).update({"color", "face", "size"})


def sanitize_html_report(html: str, allow_remote: bool = False,
                         resolve_cid: Callable[[str], str | None] | None = None) -> tuple[str, int]:
    """Cleans the HTML of a message and counts the blocked remote resources.

    Returns (clean_html, number_of_remote_resources_removed). The counter lets
    the interface offer "Show images" only when something was really blocked.

    `resolve_cid` turns the Content-ID of an `<img src="cid:...">` into a
    replacement `src` (a data: URI), or None to leave the reference as is. The
    substitution happens here, on the attribute value, before nh3 serializes
    it: whatever the value holds is escaped by nh3 and can never leave the
    attribute (a substitution on the serialized HTML could, MAIL-35).
    """
    if not html:
        return "", 0
    blocked = 0

    def attr_filter(tag: str, attr: str, value: str):
        nonlocal blocked
        low = value.strip().lower()
        if resolve_cid and tag == "img" and attr == "src" and low.startswith("cid:"):
            uri = resolve_cid(value.strip()[4:])
            if uri:
                return uri
        # Links: never data:/javascript:/vbscript: (phishing/XSS)
        if attr == "href" and low.startswith(("data:", "javascript:", "vbscript:")):
            return None
        # A link must be absolute: a relative one (or "#x") would resolve against
        # the frame itself, never against the sender's site.
        if attr == "href" and low and not low.startswith(("http://", "https://", "mailto:")):
            return None
        # Resources (images...): when remote content is blocked, allow ONLY local ones
        # (cid: embedded images, data: inline images). Blocks http(s), //host and relative URLs.
        if attr in _RESOURCE_ATTRS and not allow_remote:
            if not low.startswith(("cid:", "data:")):
                if low:
                    blocked += 1
                return None
        return value

    cleaned = nh3.clean(
        html,
        attributes=_ATTRS,
        filter_style_properties=_STYLE_PROPS,
        url_schemes={"http", "https", "mailto", "cid", "data"},
        attribute_filter=attr_filter,
        link_rel="noopener noreferrer nofollow",
        # A link never loads in the reading frame (a page dressed up as the
        # frame, with no address bar): it opens in a new window, which the
        # frame may create (sandbox="allow-popups") and nothing more.
        set_tag_attribute_values={"a": {"target": "_blank"}},
    )
    return cleaned, blocked


def sanitize_html(html: str, allow_remote: bool = False) -> str:
    return sanitize_html_report(html, allow_remote=allow_remote)[0]
