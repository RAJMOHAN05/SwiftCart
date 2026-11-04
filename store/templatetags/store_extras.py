from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django import template

register = template.Library()

# Image CDNs that resize on the fly when the URL asks for a width.
RESIZABLE_HOSTS = {"images.pexels.com", "images.unsplash.com"}


@register.filter
def img_width(url, width):
    """Return a copy of a CDN image URL sized to `width` pixels; other URLs are unchanged.

    Product photos are stored at 900px, but cards and thumbnails show them far
    smaller, so asking the CDN for a smaller file saves a lot of bandwidth.
    """
    if not url:
        return url
    parts = urlsplit(url)
    if parts.netloc not in RESIZABLE_HOSTS:
        return url
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["w"] = str(width)
    return urlunsplit(parts._replace(query=urlencode(query)))
