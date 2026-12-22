"""Tenant-aware account forms still used by django-allauth.

The product UI is the React SPA, so every server-rendered workflow form
(intake, credit, rates, payouts) was removed with the old Django UI. What
remains is what ``settings.ACCOUNT_SIGNUP_FORM_CLASS`` and
``settings.ACCOUNT_FORMS`` point at: the signup form that asks a new member
which cooler they belong to, and the login form that honours "Remember me".
"""

from allauth.account import app_settings as account_app_settings
from allauth.account.forms import LoginForm
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from .models import Cooler, Membership, normalize_msisdn
from .services import attach_membership


class MembershipSetupForm(forms.Form):
    """Account type and cooler selection shared by signup and completion."""

    account_type = forms.ChoiceField(
        label="Account type",
        choices=[("CLERK", "Clerk"), ("FARMER", "Farmer")],
        widget=forms.RadioSelect,
    )
    cooler = forms.ModelChoiceField(
        label="Cooler location",
        queryset=Cooler.objects.filter(is_subscription_active=True).order_by("name"),
        empty_label="Select a cooler",
    )
    phone_number = forms.CharField(
        required=False,
        max_length=20,
        label="Phone number",
        widget=forms.TextInput(attrs={"placeholder": "0712345678"}),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.RadioSelect):
                widget.attrs.setdefault("class", "form-check-input")
            elif not isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-control")

    def clean_account_type(self):
        value = self.cleaned_data["account_type"]
        if value not in {"CLERK", "FARMER"}:
            raise ValidationError("Choose Clerk or Farmer.")
        return value

    def clean_phone_number(self):
        raw = (self.cleaned_data.get("phone_number") or "").strip()
        if not raw:
            return ""
        return normalize_msisdn(raw)

    def clean(self):
        cleaned = super().clean()
        account_type = cleaned.get("account_type")
        phone = cleaned.get("phone_number") or ""
        if account_type == "FARMER" and not phone:
            self.add_error("phone_number", "A phone number is required for farmers.")
        cooler = cleaned.get("cooler")
        if (
            self.user is not None
            and cooler is not None
            and Membership.objects.filter(user=self.user, cooler=cooler).exists()
        ):
            self.add_error(
                "cooler",
                "You already belong to this cooler workspace.",
            )
        return cleaned

    def attach(self, user, request=None):
        """Create the membership (and farmer profile) through the shared service."""
        try:
            return attach_membership(
                user,
                self.cleaned_data["cooler"],
                self.cleaned_data["account_type"],
                phone=self.cleaned_data.get("phone_number") or "",
            )
        except IntegrityError as exc:
            raise ValidationError(
                "This registration could not be completed. Choose a different cooler."
            ) from exc


class MaziwaSignupForm(MembershipSetupForm):
    """Email signup form; allauth adds email/password on top of these fields."""

    full_name = forms.CharField(
        max_length=150,
        label="Full name",
        widget=forms.TextInput(attrs={"placeholder": "Jane Wanjiku"}),
    )

    def __init__(self, *args, **kwargs):
        self.field_order = [
            "email",
            "password1",
            "password2",
            "full_name",
            "account_type",
            "cooler",
            "phone_number",
        ]
        super().__init__(*args, **kwargs)

    def signup(self, request, user):
        user.full_name = (self.cleaned_data.get("full_name") or "").strip()
        user.save(update_fields=["full_name"])
        self.attach(user, request)


class MaziwaLoginForm(LoginForm):
    """
    Login form with short-session support.

    With "Remember me" unchecked, allauth expires the session at browser
    close; here it instead becomes a SHORT_SESSION_SECONDS sliding session
    that survives closing the browser for that long.
    """

    def login(self, request, redirect_url=None):
        response = super().login(request, redirect_url)
        remember = account_app_settings.SESSION_REMEMBER
        if remember is None:
            remember = self.cleaned_data.get("remember", False)
        if not remember:
            request.session.set_expiry(settings.SHORT_SESSION_SECONDS)
        return response
