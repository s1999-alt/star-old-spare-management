"""The project's Django Ninja API: shared auth default and error responses."""

from django.conf import settings
from ninja import NinjaAPI
from ninja.errors import ValidationError
from ninja_jwt.authentication import JWTAuth
from ninja_jwt.exceptions import AuthenticationFailed

from accounts.api import router as accounts_router
from attachments.api import router as attachments_router
from config.errors import FieldErrors
from vehicles.api import router as vehicles_router
from vehicles.owner_api import router as owner_router
from yard.api import router as yard_router

api = NinjaAPI(
    title='Star Old Spare Parts API',
    # Every endpoint needs a valid access token unless it says auth=None.
    auth=JWTAuth(),
    # Schema and interactive docs are for development only.
    openapi_url='/openapi.json' if settings.DEBUG else None,
)
api.add_router('/auth/', accounts_router)
api.add_router('/vehicles/', vehicles_router)
api.add_router('/vehicles/', attachments_router)
api.add_router('/vehicles/', owner_router)
api.add_router('/godowns/', yard_router)


@api.exception_handler(FieldErrors)
def field_errors(request, exc):
    return api.create_response(request, exc.errors, status=400)


@api.exception_handler(ValidationError)
def schema_errors(request, exc):
    """Report schema failures as 400 {field: [messages]}."""
    errors = {}
    for error in exc.errors:
        # loc is ('body', <argument name>, <field>) for request bodies.
        loc = error['loc']
        if loc[0] == 'body':
            field = str(loc[2]) if len(loc) > 2 else 'non_field_errors'
        else:
            field = str(loc[-1])
        errors.setdefault(field, []).append(error['msg'].removeprefix('Value error, '))
    return api.create_response(request, errors, status=400)


@api.exception_handler(AuthenticationFailed)  # also covers InvalidToken
def token_errors(request, exc):
    detail = exc.detail if isinstance(exc.detail, dict) else {'detail': exc.detail}
    return api.create_response(request, detail, status=401)
