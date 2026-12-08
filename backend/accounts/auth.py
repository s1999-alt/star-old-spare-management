from ninja.errors import HttpError
from ninja_jwt.authentication import JWTAuth


class SuperAdminAuth(JWTAuth):
    """A valid access token belonging to an active super admin (is_superuser)."""

    def authenticate(self, request, token):
        user = super().authenticate(request, token)  # rejects inactive users
        if not user.is_superuser:
            raise HttpError(403, 'You do not have permission to perform this action.')
        return user
