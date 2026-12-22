"""Django admin: tenant scoping for staff accounts."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client

from ..models import Cooler, Farmer, Membership
from .base import ApiTestCase

User = get_user_model()


class AdminTenantScopingTests(ApiTestCase):
    """
    ``is_staff`` must not be a master key.

    A staff account sees the rows of the coolers it belongs to and nothing
    else, a staff account with no cooperative sees no modules at all, and
    the global user list stays with superusers (it is the one screen from
    which a staff account could grant itself ``is_superuser``).
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.other_cooler = Cooler.objects.create(
            name="Other Co-op",
            county="Nakuru",
            till_or_paybill="998",
            account_prefix="OT",
        )
        cls.other_farmer = Farmer.objects.create(
            cooler=cls.other_cooler,
            member_number="OT-0001",
            full_name="O Other",
            phone_number="254700000001",
        )
        ## A manager of this workspace who has also been given admin access.
        cls.tenant_staff = User.objects.create_user(
            "tenant-staff@example.com",
            password="correct-horse-9",
            full_name="T Staff",
            is_staff=True,
        )
        Membership.objects.create(
            user=cls.tenant_staff, cooler=cls.cooler, role=Membership.Role.MANAGER
        )
        cls.tenant_staff.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="myapp")
        )

    def _browse_as(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def test_staff_sees_only_their_own_coolers_farmers(self):
        client = self._browse_as(self.tenant_staff)
        response = client.get("/admin/myapp/farmer/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("RF-0001", content)
        self.assertNotIn("OT-0001", content)

    def test_staff_cannot_open_another_tenants_object(self):
        ## Django redirects a change view for an object the queryset does not
        ## contain rather than 404ing, so the assertable property is that the
        ## staff user is sent back to their own list instead of being handed
        ## another cooperative's record.
        client = self._browse_as(self.tenant_staff)
        response = client.get(f"/admin/myapp/farmer/{self.other_farmer.pk}/change/")
        ## Django answers with a redirect to the admin index rather than a
        ## 404; what matters is that the foreign record is never rendered.
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/admin/")

    def test_staff_cannot_post_another_tenants_object(self):
        ## A scoped list alone is not enough: the POST must not write either.
        client = self._browse_as(self.tenant_staff)
        response = client.post(
            f"/admin/myapp/farmer/{self.other_farmer.pk}/change/",
            {"member_number": "OT-0001", "full_name": "Hacked", "cooler": self.other_cooler.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.other_farmer.refresh_from_db()
        self.assertEqual(self.other_farmer.full_name, "O Other")

    def test_cooler_picker_only_offers_their_own_coolers(self):
        client = self._browse_as(self.tenant_staff)
        response = client.get("/admin/myapp/milkintake/add/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Refactor Coolers", content)
        self.assertNotIn("Other Co-op", content)

    def test_cooler_filter_does_not_list_other_coolers(self):
        client = self._browse_as(self.tenant_staff)
        response = client.get("/admin/myapp/farmer/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Other Co-op", response.content.decode())

    def test_user_admin_is_superuser_only(self):
        ## The custom user model is registered under myapp, not auth: this is
        ## the one screen from which a staff account could hand itself
        ## is_superuser, so it stays closed to them.
        client = self._browse_as(self.tenant_staff)
        self.assertEqual(client.get("/admin/myapp/user/").status_code, 403)
        self.assertEqual(client.get("/admin/myapp/user/add/").status_code, 403)

    def test_staff_without_a_workspace_sees_no_modules(self):
        client = self._browse_as(self.staff)
        response = client.get("/admin/")
        self.assertEqual(response.status_code, 200)
        ## Fail closed: no cooperative, no modules, not even an empty list of
        ## every other tenant's models.
        self.assertEqual(response.context["available_apps"], [])

    def test_superuser_still_sees_every_cooler(self):
        client = self._browse_as(self.superuser)
        response = client.get("/admin/myapp/farmer/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("RF-0001", content)
        self.assertIn("OT-0001", content)
