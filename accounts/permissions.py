"""One permission class per rule. Views pick the one they need."""

from rest_framework.permissions import BasePermission

from .models import User


def _has_role(request, *roles: str) -> bool:
    user = request.user
    return bool(user and user.is_authenticated and user.role in roles)


class IsAdmin(BasePermission):
    def has_permission(self, request, view) -> bool:
        return _has_role(request, User.Role.ADMIN)


class IsStockOperator(BasePermission):
    """Load and unload: admins and technicians."""

    def has_permission(self, request, view) -> bool:
        return _has_role(request, User.Role.ADMIN, User.Role.TECHNICIAN)


class IsDashboardViewer(BasePermission):
    """Dashboard: admins and auditors."""

    def has_permission(self, request, view) -> bool:
        return _has_role(request, User.Role.ADMIN, User.Role.AUDITOR)
