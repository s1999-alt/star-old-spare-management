from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from ninja import Router, Status
from ninja.errors import HttpError
from ninja.throttling import AnonRateThrottle
from ninja_jwt.exceptions import TokenError
from ninja_jwt.settings import api_settings
from ninja_jwt.token_blacklist.models import OutstandingToken
from ninja_jwt.tokens import RefreshToken
from ninja_jwt.utils import datetime_from_epoch

from config.errors import FieldErrors

from .auth import SuperAdminAuth
from .schemas import (
    DetailOut,
    LoginIn,
    LoginOut,
    RefreshIn,
    TokenPairOut,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)

User = get_user_model()

router = Router(tags=['auth'])
super_admin = SuperAdminAuth()


class LoginThrottle(AnonRateThrottle):
    """Per client IP; slows password guessing."""

    scope = 'login'


@router.post('login/', auth=None, throttle=[LoginThrottle('10/min')], response=LoginOut)
def login(request, payload: LoginIn):
    user = authenticate(request, email=payload.email, password=payload.password)
    if user is None:
        raise HttpError(401, 'No active account found with the given credentials')

    refresh = RefreshToken.for_user(user)
    refresh['email'] = user.email
    refresh['name'] = user.name
    refresh['is_staff'] = user.is_staff
    refresh['is_superuser'] = user.is_superuser
    if api_settings.UPDATE_LAST_LOGIN:
        update_last_login(None, user)
    return {'access': str(refresh.access_token), 'refresh': str(refresh), 'user': user}


@router.post('refresh/', auth=None, response={200: TokenPairOut, 401: DetailOut})
def refresh_tokens(request, payload: RefreshIn):
    """Rotates the pair: the refresh token sent here cannot be used again."""
    try:
        token = RefreshToken(payload.refresh)  # also rejects blacklisted tokens
    except TokenError as exc:
        return Status(401, {'detail': str(exc)})

    user = User.objects.filter(pk=token.get(api_settings.USER_ID_CLAIM), is_active=True).first()
    if user is None:
        return Status(401, {'detail': 'No active account found for the given token.'})

    token.blacklist()
    token.set_jti()
    token.set_exp()
    token.set_iat()
    # Record the new token so it is listed against the user in the admin.
    OutstandingToken.objects.create(
        user=user,
        jti=token[api_settings.JTI_CLAIM],
        token=str(token),
        created_at=token.current_time,
        expires_at=datetime_from_epoch(token['exp']),
    )
    return Status(200, {'access': str(token.access_token), 'refresh': str(token)})


@router.post('logout/', response={204: None, 400: DetailOut})
def logout(request, payload: RefreshIn):
    """Blacklists the refresh token."""
    try:
        RefreshToken(payload.refresh).blacklist()
    except TokenError:
        return Status(400, {'detail': 'Invalid or expired token.'})
    return Status(204, None)


@router.get('me/', response=UserOut)
def me(request):
    return request.auth


# Super admins manage accounts. No delete: deactivate with is_active=false.


@router.get('users/', auth=super_admin, response=list[UserOut])
def list_users(
    request,
    is_staff: bool | None = None,
    is_superuser: bool | None = None,
    is_active: bool | None = None,
):
    """Optional filters: ?is_staff=false&is_superuser=false lists brokers."""
    filters = {'is_staff': is_staff, 'is_superuser': is_superuser, 'is_active': is_active}
    return User.objects.filter(**{k: v for k, v in filters.items() if v is not None})


@router.post('users/', auth=super_admin, response={201: UserOut})
def create_user(request, payload: UserCreateIn):
    data = payload.dict()
    password = data.pop('password')

    if User.objects.filter(email__iexact=payload.email).exists():
        raise FieldErrors({'email': ['A user with this email already exists.']})
    if password:
        try:
            validate_password(password, user=User(email=payload.email, name=payload.name))
        except ValidationError as exc:
            raise FieldErrors({'password': exc.messages})
    elif payload.is_staff or payload.is_superuser:
        raise FieldErrors({'password': ['Staff and super admins need a password.']})

    # None -> unusable password
    return Status(201, User.objects.create_user(password=password or None, **data))


@router.get('users/{int:user_id}/', auth=super_admin, response=UserOut)
def get_user(request, user_id: int):
    return get_object_or_404(User, pk=user_id)


@router.patch('users/{int:user_id}/', auth=super_admin, response=UserOut)
def update_user(request, user_id: int, payload: UserUpdateIn):
    user = get_object_or_404(User, pk=user_id)
    changes = payload.dict(exclude_unset=True)

    # Stop a super admin from locking themselves out.
    if user == request.auth and (
        changes.get('is_active') is False or changes.get('is_superuser') is False
    ):
        raise FieldErrors({'non_field_errors': ['You cannot deactivate or demote your own account.']})
    if changes.get('is_superuser'):
        changes['is_staff'] = True

    for field, value in changes.items():
        setattr(user, field, value)
    user.save()
    return user
