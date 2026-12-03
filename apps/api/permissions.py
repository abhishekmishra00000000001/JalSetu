"""Small group-based role helpers and DRF permissions."""
from rest_framework.permissions import BasePermission, SAFE_METHODS


def has_role(user, *roles):
    """Return whether an authenticated user belongs to any named role group."""
    return bool(
        user
        and user.is_authenticated
        and user.groups.filter(name__in=roles).exists()
    )


def is_admin(user):
    """Treat Django staff/superusers and the admin group as administrators."""
    return bool(
        user
        and user.is_authenticated
        and (user.is_staff or user.is_superuser or has_role(user, "admin"))
    )


def is_official(user):
    """Check official or administrator access."""
    return is_admin(user) or has_role(user, "official")


class IsOfficialOrAdmin(BasePermission):
    """Restrict audit and dashboard data to officials and administrators."""

    def has_permission(self, request, view):
        return is_official(request.user)


class IsOfficialOrAdminReadOnly(BasePermission):
    """Allow public reads and reserve schedule generation for officials/admins."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or is_official(request.user)
