"""Role-aware API permissions."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from ..models import Membership

MANAGER_CLERK = (
    Membership.Role.MANAGER,
    Membership.Role.CLERK,
    ## A cooler super admin manages one cooler with manager-level powers;
    ## IsCoolerMember still pins every request to that cooler.
    Membership.Role.COOLER_ADMIN,
)
FARMER_CLERK = (Membership.Role.FARMER, Membership.Role.CLERK)

## Manager-level authority: the cooler manager and the one-cooler super admin.
## Anything that moves money or changes payout rules sits behind this.
MANAGER_LEVEL = (Membership.Role.MANAGER, Membership.Role.COOLER_ADMIN)

## Every seat in the workspace. Self-service actions a farmer may perform on
## their own behalf (e.g. prompting an STK push) plus everything staff do.
ALL_MEMBER_ROLES = (
    Membership.Role.MANAGER,
    Membership.Role.CLERK,
    Membership.Role.COOLER_ADMIN,
    Membership.Role.FARMER,
)

## The one role a visitor may claim for themselves at signup.
##
## Deliberately FARMER only. Both signup screens say the same thing
## ("a manager can approve clerk access when needed"), and ApproveClerk is
## how a clerk is actually made. Allowing CLERK here would let anyone on the
## internet enumerate the active coolers (GET /auth/registration-options/ is
## anonymous) and join any of them as a clerk, which unlocks the member
## register including national IDs, the whole agrovet credit ledger and every
## payment phone number. Manager and cooler super admin are granted by staff
## or a superuser only.
SELF_SERVE_ROLES = (Membership.Role.FARMER,)

MEMBER_ROLES = {
    Membership.Role.MANAGER,
    Membership.Role.CLERK,
    Membership.Role.FARMER,
    Membership.Role.COOLER_ADMIN,
}


class IsCoolerMember(BasePermission):
    """The requester must hold an active role in the active cooler workspace."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_superuser or user.is_staff:
            return True
        return getattr(request, "role", None) in MEMBER_ROLES and getattr(
            request, "cooler", None
        ) is not None


class HasRole(IsCoolerMember):
    """Allow only the roles declared on the view (``view.allowed_roles``)."""

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        allowed = getattr(view, "allowed_roles", None)
        if not allowed:
            ## Fail closed: a view that forgot to declare its roles must not
            ## open itself to every member of the workspace.
            return False
        if request.user.is_superuser or request.user.is_staff:
            return True
        return getattr(request, "role", None) in allowed


class IsWriteRole(HasRole):
    """SAFE_METHODS are open to every member; writes need ``allowed_roles``."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return IsCoolerMember.has_permission(self, request, view)
        return super().has_permission(request, view)


class IsSuperUser(BasePermission):
    """
    Only a genuine Django superuser.

    ``is_staff`` deliberately does not pass: staff can operate the cooler
    workspaces, but only a real superuser may mint a cooler super admin.
    """

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_superuser)
