from django.contrib import admin
from django.urls import include, path, re_path

from myapp import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("api/v1/", include("myapp.api.urls")),
    path("", include("myapp.urls")),
    ## SPA fallback — registered LAST on purpose. Everything the API, admin,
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
