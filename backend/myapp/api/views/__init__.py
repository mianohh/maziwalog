"""
REST API views mounted at /api/v1/, split by resource.

``myapp.api.urls`` imports this package as ``views`` and references the
classes below; the re-exports keep that contract while each module stays
small enough to read in one sitting.

Auth
    POST   /api/v1/auth/token/                      Email + password -> identity + token
    GET    /api/v1/auth/me/                         Current identity
    GET    /api/v1/auth/session-token/              Session cookie -> API token
    POST   /api/v1/auth/register/                   Self-service signup
    GET    /api/v1/auth/registration-options/       Coolers open for signup
    POST   /api/v1/auth/workspace-setup/            Join a cooler workspace
    POST   /api/v1/auth/approve-clerk/              Manager promotes a member
    POST   /api/v1/auth/password-reset/             Request reset email
    POST   /api/v1/auth/password-reset/confirm/…/   Confirm new password
    POST   /api/v1/auth/logout/                     Revoke API token

Superuser only (a genuine is_superuser - staff does not qualify)
    GET    /api/v1/admin/cooler-admins/             Every cooler super admin
    POST   /api/v1/admin/cooler-admins/             Grant COOLER_ADMIN in one cooler
    DELETE /api/v1/admin/cooler-admins/<id>/        Revoke the grant

Business (cooler-scoped via X-Cooler-ID)
    GET/POST /dashboard/, /farmers/, /intake/, /store-credit/,
    /statements/ (+ detail, mark-paid, pdf), /cooler/rates/,
    /farmer/portal/, /payments/ (+ stk-push, status)
"""

from .auth import (
    ApproveClerk,
    CurrentUser,
    Logout,
    ObtainToken,
    PasswordReset,
    PasswordResetConfirm,
    Register,
    RegistrationOptions,
    SessionToken,
    WorkspaceSetup,
)
from .cooler_admins import CoolerAdminDetail, CoolerAdminList
from .credits import StoreCreditListCreate
from .dashboard import Dashboard
from .farmers import FarmerListCreate
from .intake import IntakeListCreate
from .payments import PaymentList, PaymentStatus, StkPush
from .portal import FarmerPortal
from .rates import CoolerRates
from .statements import (
    StatementDetail,
    StatementListCreate,
    StatementMarkPaid,
    StatementPdf,
)

__all__ = [
    "ApproveClerk",
    "CoolerAdminDetail",
    "CoolerAdminList",
    "CoolerRates",
    "CurrentUser",
    "Dashboard",
    "FarmerListCreate",
    "FarmerPortal",
    "IntakeListCreate",
    "Logout",
    "ObtainToken",
    "PasswordReset",
    "PasswordResetConfirm",
    "PaymentList",
    "PaymentStatus",
    "Register",
    "RegistrationOptions",
    "SessionToken",
    "StatementDetail",
    "StatementListCreate",
    "StatementMarkPaid",
    "StatementPdf",
    "StkPush",
    "StoreCreditListCreate",
    "WorkspaceSetup",
]
