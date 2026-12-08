from datetime import datetime
from typing import Annotated

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ninja import Schema
from pydantic import AfterValidator, ConfigDict, StringConstraints


def _email(value: str) -> str:
    try:
        validate_email(value)
    except ValidationError:
        raise ValueError('Enter a valid email address.')
    return value.lower()


Email = Annotated[str, StringConstraints(max_length=254), AfterValidator(_email)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Phone = Annotated[str, StringConstraints(max_length=20)]
Location = Annotated[str, StringConstraints(max_length=120)]
Required = Annotated[str, StringConstraints(min_length=1)]


class Input(Schema):
    model_config = ConfigDict(str_strip_whitespace=True)


class LoginIn(Input):
    email: Required
    password: Required


class RefreshIn(Input):
    refresh: Required


class UserCreateIn(Input):
    email: Email
    name: Name
    phone: Phone | None = None
    location: Location | None = None
    # Optional: leave it out for a broker who should not be able to log in.
    password: str = ''
    is_staff: bool = False
    is_superuser: bool = False


class UserUpdateIn(Input):
    """PATCH body: only the fields that are sent get changed. Email is not editable."""

    name: Name = None
    phone: Phone | None = None
    location: Location | None = None
    is_staff: bool = None
    is_superuser: bool = None
    is_active: bool = None


class UserOut(Schema):
    id: int
    email: str
    name: str
    phone: str | None
    location: str | None
    role: str
    is_staff: bool
    is_superuser: bool
    is_active: bool
    date_joined: datetime


class TokenPairOut(Schema):
    access: str
    refresh: str


class LoginOut(TokenPairOut):
    user: UserOut


class DetailOut(Schema):
    detail: str
