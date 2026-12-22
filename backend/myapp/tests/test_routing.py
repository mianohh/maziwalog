"""URL routing: the Django admin, the health probe and the SPA fallback."""

from django.test import TestCase


class AdminRoutingTests(TestCase):
    ## /admin without the trailing slash used to fall through to the SPA
    ## fallback, which served index.html and dropped the visitor on the
    ## marketing landing page.

    def test_admin_without_trailing_slash_redirects_to_the_admin(self):
        response = self.client.get("/admin", follow=False)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/admin/")

    def test_admin_keeps_the_query_string(self):
        response = self.client.get("/admin?next=/app", follow=False)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/admin/?next=/app")

    def test_admin_login_page_is_reachable(self):
        response = self.client.get("/admin/")
        self.assertRedirects(response, "/admin/login/?next=/admin/")

    def test_admin_login_page_renders(self):
        response = self.client.get("/admin/login/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Log in", response.content)


class SpaFallbackTests(TestCase):
    def test_app_route_serves_the_spa_shell(self):
        response = self.client.get("/app/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response["Content-Type"])

    def test_unknown_api_path_still_404s(self):
        response = self.client.get("/api/v1/not-a-real-endpoint/")
        self.assertEqual(response.status_code, 404)

    def test_health_probe_stays_a_server_route(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
