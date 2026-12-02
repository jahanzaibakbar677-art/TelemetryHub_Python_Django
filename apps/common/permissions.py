from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsAdminRole(BasePermission):
    """Grants access only to users with the administrator role."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_admin_role)


class IsOwnerOrAdmin(BasePermission):
    """Object-level permission: owners (or admins) may act on an object.

    Expects the object to expose an `owner` attribute, or to define
    `is_owned_by(user)` for more complex ownership checks (e.g. telemetry
    readings owned via their device).
    """

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_admin_role:
            return True
        if hasattr(obj, "is_owned_by"):
            return obj.is_owned_by(user)
        owner = getattr(obj, "owner", None)
        return owner is not None and owner == user


class ReadOnlyOrAdmin(BasePermission):
    """Any authenticated user may read; only admins may write."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.is_admin_role
