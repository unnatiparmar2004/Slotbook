from rest_framework import permissions

from accounts.models import UserRole


class IsVenueOwner(permissions.BasePermission):
    """
    Permission check for users who hold the OWNER role.
    """

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == UserRole.OWNER
        )


class IsCustomer(permissions.BasePermission):
    """
    Permission check for users who hold the CUSTOMER role.
    """

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == UserRole.CUSTOMER
        )


class IsVenueOwnerOrReadOnly(permissions.BasePermission):
    """
    Allows read-only access to anyone, but only venue owners can edit.
    For object-level checks, verifies the user is the owner of the venue.
    """

    def has_permission(self, request, view) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == UserRole.OWNER
        )

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return True
        # If obj has owner attribute (Venue)
        if hasattr(obj, "owner"):
            return obj.owner == request.user
        # If obj is a Slot, check its venue's owner
        if hasattr(obj, "venue"):
            return obj.venue.owner == request.user
        return False

