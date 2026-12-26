import html
import json
import re
from pathlib import Path
from django.conf import settings
from django.http import HttpResponsePermanentRedirect


SITE_URL = "https://keralakkaramatrimony.com"
SITE_NAME = "Keralakkara Matrimony"
SOCIAL_IMAGE = f"{SITE_URL}/assets/images/og-banner.jpg"


class CanonicalDomainMiddleware:
    """Redirect the www alias to the canonical HTTPS apex domain."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.get_host().lower() == "www.keralakkaramatrimony.com":
            destination = f"{SITE_URL}{request.get_full_path()}"
            return HttpResponsePermanentRedirect(destination)
        return self.get_response(request)


def _manifest():
    manifest_path = Path(settings.BASE_DIR) / "dist" / "seo-manifest.json"
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"pages": {}, "landingPages": []}


def page_metadata(pathname):
    manifest = _manifest()
    for page in manifest["landingPages"]:
        if pathname == page["path"]:
            return {**page, "indexable": True}

    if pathname.startswith("/profiles/"):
        return {"title": "Matrimony Profile | Keralakkara Matrimony", "description": "View a matrimonial profile on Keralakkara Matrimony.", "indexable": False}
    if pathname.startswith("/search-matches"):
        return {"title": "Private Match Search | Keralakkara Matrimony", "description": "Search matches in your Keralakkara Matrimony account.", "indexable": False}
    if pathname.startswith("/reset-password/"):
        return manifest["pages"].get("/reset-password", {"title": "Reset Your Password | Keralakkara Matrimony", "description": "Set a new password for your Keralakkara Matrimony account.", "indexable": False})
    if pathname.startswith("/admin") or pathname in {"/dashboard", "/profile", "/interests", "/shortlist", "/settings", "/messages", "/photos"} or pathname.startswith("/profile/"):
        return {"title": "Member Account | Keralakkara Matrimony", "description": "Manage your Keralakkara Matrimony account.", "indexable": False}

    return manifest["pages"].get(pathname, manifest["pages"].get("/404", {
        "title": "Page Not Found | Keralakkara Matrimony",
        "description": "The requested page could not be found on Keralakkara Matrimony.",
        "indexable": False,
    }))


def _set_meta(document, attribute, key, value):
    escaped_key = re.escape(key)
    pattern = re.compile(rf'<meta\s+{attribute}=["\']{escaped_key}["\'][^>]*?/?>', re.IGNORECASE)
    tag = f'<meta {attribute}="{html.escape(key, quote=True)}" content="{html.escape(str(value), quote=True)}" />'
    if pattern.search(document):
        return pattern.sub(lambda _: tag, document, count=1)
    return document.replace("</head>", f"    {tag}\n  </head>", 1)


def apply_page_metadata(document, pathname):
    page = page_metadata(pathname)
    canonical = f"{SITE_URL}{pathname if pathname != '/' else '/'}"
    document = re.sub(r"<title>[\s\S]*?</title>", f"<title>{html.escape(page['title'])}</title>", document, count=1, flags=re.IGNORECASE)
    tags = {
        ("name", "description"): page["description"],
        ("name", "robots"): "index, follow, max-image-preview:large" if page.get("indexable") else "noindex, nofollow",
        ("name", "author"): SITE_NAME,
        ("property", "og:type"): "website",
        ("property", "og:site_name"): SITE_NAME,
        ("property", "og:title"): page["title"],
        ("property", "og:description"): page["description"],
        ("property", "og:url"): canonical,
        ("property", "og:image"): SOCIAL_IMAGE,
        ("property", "og:image:width"): "1200",
        ("property", "og:image:height"): "630",
        ("property", "og:locale"): "en_IN",
        ("name", "twitter:card"): "summary_large_image",
        ("name", "twitter:title"): page["title"],
        ("name", "twitter:description"): page["description"],
        ("name", "twitter:image"): SOCIAL_IMAGE,
    }
    for (attribute, key), value in tags.items():
        document = _set_meta(document, attribute, key, value)

    canonical_tag = f'<link rel="canonical" href="{canonical}" />'
    document, count = re.subn(r'<link\s+rel=["\']canonical["\'][^>]*?/?>', canonical_tag, document, count=1, flags=re.IGNORECASE)
    if not count:
        document = document.replace("</head>", f"    {canonical_tag}\n  </head>", 1)

    if pathname != "/":
        document = re.sub(r'<script\s+id=["\']site-structured-data["\'][\s\S]*?</script>', "", document, count=1, flags=re.IGNORECASE)
    return document
