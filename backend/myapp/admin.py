"""Django admin registrations for the whole MaziwaLog ledger."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    Cooler,
    DailyMilkRate,
    Farmer,
    Membership,
    MilkIntake,
    MonthlyStatement,
    MpesaTransaction,
    StoreCreditTransaction,
    User,
)


def _staff_cooler_ids(user) -> list:
    """The coolers ``user`` belongs to, i.e. the tenants it may see."""
    return list(Membership.objects.filter(user=user).values_list("cooler_id", flat=True))


def _is_superuser(request) -> bool:
    user = getattr(request, "user", None)
    return bool(user and user.is_active and user.is_superuser)


class CoolerScopedAdmin:
    """
    Object-level tenant scoping for the admin.

    ``is_staff`` used to be a master key: any staff account could open every
    cooperative's farmers, national IDs, credit ledger and payment phone
    numbers, and could point the ``cooler`` foreign key at another tenant.
    Rows are now filtered to the coolers the staff user is a member of, so a
    direct POST to another cooperative's object URL 404s instead of writing.

    ``cooler_field`` is the column that ties a row to its tenant. ``Cooler``
    overrides it with None because a cooler *is* the tenant.
    """

    cooler_field = "cooler"

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        cooler_ids = _staff_cooler_ids(request.user)
        if not cooler_ids:
            return queryset.none()
        if self.cooler_field is None:
            return queryset.filter(pk__in=cooler_ids)
        return queryset.filter(**{f"{self.cooler_field}_id__in": cooler_ids})

    def has_module_permission(self, request):
        if not request.user.is_active or not request.user.is_staff:
            return False
        if request.user.is_superuser:
            return True
        ## Fail closed: a staff account with no cooperative sees no modules.
        return Membership.objects.filter(user=request.user).exists()

    def get_list_filter(self, request):
        ## The cooler filter is built from every Cooler row, so it would list
        ## other cooperatives' names to a tenant staff user. A staff account
        ## only ever sees its own workspace, where the filter says nothing
        ## they do not already know.
        filters = super().get_list_filter(request)
        if request.user.is_superuser:
            return filters
        if isinstance(filters, str):
            filters = [filters]
        return [name for name in filters if name != "cooler"]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        ## A scoped list is not enough: the cooler dropdown would still let a
        ## staff user attach a row to a cooperative they are not in.
        if db_field.name == "cooler" and not request.user.is_superuser:
            kwargs["queryset"] = Cooler.objects.filter(
                pk__in=_staff_cooler_ids(request.user)
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class SuperuserOnlyAdmin:
    """
    Users are global rather than tenant-scoped, so only superusers manage
    them. Anything else would let a staff account edit permissions it does
    not own, starting with its own ``is_superuser`` flag.
    """

    def has_module_permission(self, request):
        return _is_superuser(request)

    def has_view_permission(self, request, obj=None):
        return _is_superuser(request)

    def has_add_permission(self, request, obj=None):
        return _is_superuser(request)

    def has_change_permission(self, request, obj=None):
        return _is_superuser(request)

    def has_delete_permission(self, request, obj=None):
        return _is_superuser(request)


@admin.register(User)
class UserAdmin(SuperuserOnlyAdmin, BaseUserAdmin):
    ordering = ("email",)
    list_display = ("email", "full_name", "is_active", "is_staff", "date_joined")
    search_fields = ("email", "full_name")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("full_name", "phone_number")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "full_name", "password1", "password2", "is_staff"),
            },
        ),
    )


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        cooler_ids = _staff_cooler_ids(request.user)
        if not cooler_ids:
            return queryset.none()
        return queryset.filter(cooler_id__in=cooler_ids)

    ## Roles are granted through the API (a manager promotes a farmer to
    ## clerk, a superuser creates a cooler admin). Allowing the admin to edit
    ## them as well would hand every staff account a second, quieter route to
    ## promoting itself.
    def has_add_permission(self, request, obj=None):
        return _is_superuser(request)

    def has_change_permission(self, request, obj=None):
        return _is_superuser(request)

    def has_delete_permission(self, request, obj=None):
        return _is_superuser(request)


@admin.register(Cooler)
class CoolerAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    cooler_field = None
    list_display = ("name", "county", "till_or_paybill", "is_subscription_active", "created_at")
    search_fields = ("name", "county")
    list_filter = ("is_subscription_active", "county")
    inlines = [MembershipInline]

    ## Creating or deleting a cooperative is a platform-level action; a staff
    ## account may only administer the one it belongs to.
    def has_add_permission(self, request):
        return _is_superuser(request)

    def has_delete_permission(self, request, obj=None):
        return _is_superuser(request)


@admin.register(DailyMilkRate)
class DailyMilkRateAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    list_display = ("cooler", "effective_date", "rate_per_litre_kes")
    list_filter = ("cooler",)


@admin.register(Farmer)
class FarmerAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    list_display = ("member_number", "full_name", "phone_number", "cooler", "is_active")
    list_filter = ("cooler", "is_active")
    search_fields = ("member_number", "full_name", "phone_number")


@admin.register(MilkIntake)
class MilkIntakeAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    list_display = (
        "collection_date",
        "session",
        "farmer",
        "accepted_litres",
        "rejected_litres",
        "cooler",
    )
    list_filter = ("cooler", "session", "collection_date")
    search_fields = ("farmer__member_number", "farmer__full_name")


@admin.register(StoreCreditTransaction)
class StoreCreditTransactionAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    list_display = ("transaction_date", "farmer", "item_name", "total_amount_kes", "cooler")
    list_filter = ("cooler",)


@admin.register(MonthlyStatement)
class MonthlyStatementAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    list_display = (
        "farmer",
        "year",
        "month",
        "carried_forward_kes",
        "gross_earnings_kes",
        "store_credit_deducted_kes",
        "net_payout_kes",
        "payout_status",
    )
    list_filter = ("cooler", "payout_status", "year")
    search_fields = ("farmer__member_number", "farmer__full_name", "coop_mpesa_payout_receipt")


@admin.register(MpesaTransaction)
class MpesaTransactionAdmin(CoolerScopedAdmin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "account_reference",
        "amount_kes",
        "purpose",
        "status",
        "mpesa_receipt_number",
    )
    list_filter = ("cooler", "purpose", "status")
    search_fields = ("checkout_request_id", "mpesa_receipt_number", "account_reference")
    readonly_fields = [f.name for f in MpesaTransaction._meta.fields]
