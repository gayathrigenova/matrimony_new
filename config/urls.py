
import mimetypes
import re
from pathlib import Path

from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.http import FileResponse, HttpResponse, HttpResponseNotFound, JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve
from config.seo import apply_page_metadata, page_metadata


FRONTEND_DIR = Path(settings.BASE_DIR) / "dist"
FRONTEND_ASSETS_DIR = FRONTEND_DIR / "assets"


def health_check(request):
    return JsonResponse({
        "status": "ok",
        "service": "matrimony-api"
    })


def frontend(request):
    route = request.path.strip("/")
    route_file = (FRONTEND_DIR / route / "index.html") if route else FRONTEND_DIR / "index.html"
    try:
        route_file = route_file.resolve(strict=True)
        route_file.relative_to(FRONTEND_DIR.resolve())
    except (OSError, ValueError):
        route_file = FRONTEND_DIR / "index.html"

    index_file = route_file if route_file.is_file() else FRONTEND_DIR / "index.html"

    if not index_file.exists():
        return JsonResponse(
            {
                "status": "error",
                "detail": "React build not found"
            },
            status=503
        )

    document = index_file.read_text(encoding="utf-8")
    document = apply_page_metadata(document, request.path.rstrip("/") or "/")
    known_route = (
        request.path == "/"
        or request.path.rstrip("/") in {
            "/search", "/membership", "/registration", "/login", "/contact", "/faq",
            "/profiles", "/registration-details", "/registration-details3", "/forgot-password",
            "/dashboard", "/profile", "/profile/edit", "/search-matches", "/interests",
            "/shortlist", "/messages", "/photos", "/settings",
        }
        or re.fullmatch(r"/profiles/[^/]+/?", request.path)
        or re.fullmatch(r"/search-matches/[^/]+/?", request.path)
        or re.fullmatch(r"/reset-password/[^/]+/[^/]+/?", request.path)
        or re.fullmatch(r"/admin0005/(?:login|dashboard|faqs|reports|view/\d+|edit/\d+)/?", request.path)
        or index_file != FRONTEND_DIR / "index.html"
    )
    response = HttpResponse(document, content_type="text/html", status=200 if known_route else 404)
    if not page_metadata(request.path.rstrip("/") or "/").get("indexable"):
        response["X-Robots-Tag"] = "noindex, nofollow"
    return response


def seo_public_file(request, path):
    public_file = (FRONTEND_DIR / path).resolve()
    try:
        public_file.relative_to(FRONTEND_DIR.resolve())
    except ValueError:
        return HttpResponseNotFound("File not found", content_type="text/plain")
    if not public_file.is_file():
        return HttpResponseNotFound("File not found", content_type="text/plain")
    return FileResponse(public_file.open("rb"), content_type=mimetypes.guess_type(public_file.name)[0] or "application/octet-stream")


def public_profile_media(request, path):
    response = serve(request, path, document_root=settings.MEDIA_ROOT / "profiles")
    response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return response


def frontend_asset(request, path):
    assets_directory = FRONTEND_ASSETS_DIR.resolve()
    try:
        asset_file = (assets_directory / path).resolve(strict=True)
        asset_file.relative_to(assets_directory)
    except (OSError, ValueError):
        return HttpResponseNotFound(
            "Asset not found",
            content_type="text/plain",
        )

    if not asset_file.is_file():
        return HttpResponseNotFound(
            "Asset not found",
            content_type="text/plain",
        )

    return FileResponse(
        asset_file.open("rb"),
        content_type=mimetypes.guess_type(asset_file.name)[0]
        or "application/octet-stream",
    )


urlpatterns = [
    # Health check
    path("health/", health_check, name="health-check"),
    path("robots.txt", lambda request: seo_public_file(request, "robots.txt"), name="robots-txt"),
    path("sitemap.xml", lambda request: seo_public_file(request, "sitemap.xml"), name="sitemap-xml"),

    # React admin routes must precede Django's /admin0005/ mount.
    re_path(
        r"^admin0005/(?:login|dashboard|faqs|reports|view/\d+|edit/\d+)/?$",
        frontend,
        name="admin-frontend",
    ),

    # Django admin
    path("admin0005/", admin.site.urls),

    # Registration API
    path("api/registrations/", include("registrations.urls")),

    # Account / Login API
    path("api/accounts/", include("accounts.urls")),
    path("api/profile/deactivation/", include("accounts.deactivation_urls")),

    # Public contact enquiries
    path("api/enquiries/", include("enquiries.urls")),

    # Membership payments and contact credits
    path("api/memberships/", include("memberships.urls")),

    # Admin Panel API
    path("api/adminpanel/", include("adminpanel.urls")),

    # React Vite assets
    path(
        "assets/<path:path>",
        frontend_asset,
    ),

    # React root files
    re_path(
        r"^(?P<path>favicon\.svg|icons\.svg)$",
        serve,
        {"document_root": FRONTEND_DIR}
    ),

    # React homepage
    path("", frontend, name="frontend"),

    # React Router pages
    re_path(
        r"^(?!api/|admin/|assets/|static/|media/|health/).*",
        frontend
    ),
]


if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
else:
    urlpatterns += [
        re_path(
            r"^media/profiles/(?P<path>(?!pending_gallery/|pending_changes/).*)$",
            public_profile_media,
            name="production-profile-media",
        ),
    ]
