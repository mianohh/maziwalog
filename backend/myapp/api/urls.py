"""REST API routes mounted at /api/v1/."""

from django.urls import path

from . import views

urlpatterns = [
    ## Auth
    path("auth/token/", views.ObtainToken.as_view(), name="api_token"),
    path("auth/me/", views.CurrentUser.as_view(), name="api_me"),
    path("auth/session-token/", views.SessionToken.as_view(), name="api_session_token"),
    path("auth/register/", views.Register.as_view(), name="api_register"),
    path(
        "auth/registration-options/",
        views.RegistrationOptions.as_view(),
        name="api_registration_options",
    ),
    path(
        "auth/workspace-setup/",
        views.WorkspaceSetup.as_view(),
        name="api_workspace_setup",
    ),
    path("auth/approve-clerk/", views.ApproveClerk.as_view(), name="api_approve_clerk"),
    ## Superuser administration
    path(
        "admin/cooler-admins/",
        views.CoolerAdminList.as_view(),
        name="api_cooler_admins",
    ),
    path(
        "admin/cooler-admins/<int:pk>/",
        views.CoolerAdminDetail.as_view(),
        name="api_cooler_admin_detail",
    ),
    path("auth/password-reset/", views.PasswordReset.as_view(), name="api_password_reset"),
    path(
        "auth/password-reset/confirm/<str:uid>/<str:token>/",
        views.PasswordResetConfirm.as_view(),
        name="api_password_reset_confirm",
    ),
    path("auth/logout/", views.Logout.as_view(), name="api_logout"),
    ## Dashboard
    path("dashboard/", views.Dashboard.as_view(), name="api_dashboard"),
    ## Farmers
    path("farmers/", views.FarmerListCreate.as_view(), name="api_farmers"),
    path(
        "farmers/<str:member_no>/summary/",
        views.FarmerSummary.as_view(),
        name="api_farmer_summary",
    ),
    ## Intake
    path("intake/", views.IntakeListCreate.as_view(), name="api_intake"),
    ## Store credit
    path("store-credit/", views.StoreCreditListCreate.as_view(), name="api_store_credit"),
    ## Statements
    path("statements/", views.StatementListCreate.as_view(), name="api_statements"),
    path(
        "statements/<int:pk>/detail/",
        views.StatementDetail.as_view(),
        name="api_statement_detail",
    ),
    path(
        "statements/<int:pk>/mark-paid/",
        views.StatementMarkPaid.as_view(),
        name="api_statement_mark_paid",
    ),
    path(
        "statements/<int:pk>/pdf/",
        views.StatementPdf.as_view(),
        name="api_statement_pdf",
    ),
    ## Cooler rates
    path("cooler/rates/", views.CoolerRates.as_view(), name="api_cooler_rates"),
    ## Farmer portal
    path("farmer/portal/", views.FarmerPortal.as_view(), name="api_farmer_portal"),
    ## Payments
    path("payments/", views.PaymentList.as_view(), name="api_payments"),
    path("payments/stk-push/", views.StkPush.as_view(), name="api_stk_push"),
    path(
        "payments/status/<str:checkout_id>/",
        views.PaymentStatus.as_view(),
        name="api_payment_status",
    ),
]
