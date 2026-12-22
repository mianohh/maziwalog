from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from myapp import views

urlpatterns = [
    ## /admin without the trailing slash used to fall through to the SPA
    ## below (the SPA fallback only excludes "admin/"), which dropped the
    ## visitor on the marketing landing page. Send it to the real admin.
    path(
        "admin",
        RedirectView.as_view(url="/admin/", permanent=False, query_string=True),
        name="admin-redirect",
    ),
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("api/v1/", include("myapp.api.urls")),
    path("", include("myapp.urls")),
    ## SPA fallback - registered LAST on purpose. Everything the API, admin,
    ## allauth, health and the M-Pesa webhook didn't claim is a client-side
    ## route: serve index.html so a refresh on /app/… never 404s. API-shaped
    ## prefixes are excluded so a typo'd endpoint still 404s instead of
    ## returning HTML.
    re_path(
        r"^(?!api/|admin/|accounts/|static/)(?P<path>.*)$",
        views.spa,
        name="spa",
    ),
]
