"""Server routes: health, SPA root, M-Pesa webhook. Product UI is the React SPA."""

from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("", views.home, name="home"),
    path("payments/daraja/callback/", views.daraja_callback, name="daraja_callback"),
]
