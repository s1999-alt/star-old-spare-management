from datetime import datetime
from typing import Annotated

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ninja import Schema
from pydantic import AfterValidator, StringConstraints

from accounts.schemas import Input

from .models import clean_aadhaar, clean_pan


def _blank_to_none(value: str) -> str | None:
    return value or None


def _email(value: str) -> str | None:
    if not value:
        return None
    try:
        validate_email(value)
    except ValidationError:
        raise ValueError('Enter a valid email address.')
    return value.lower()


def _checked(clean):
    def check(value: str) -> str | None:
        if not value:
            return None
        try:
            return clean(value)
        except ValidationError as error:
            raise ValueError(error.messages[0])

    return check


Name = Annotated[str, StringConstraints(max_length=120), AfterValidator(_blank_to_none)]
Phone = Annotated[str, StringConstraints(max_length=20), AfterValidator(_blank_to_none)]
Email = Annotated[str, StringConstraints(max_length=254), AfterValidator(_email)]
Address = Annotated[str, AfterValidator(_blank_to_none)]
Aadhaar = Annotated[str, StringConstraints(max_length=20), AfterValidator(_checked(clean_aadhaar))]
Pan = Annotated[str, StringConstraints(max_length=20), AfterValidator(_checked(clean_pan))]


class OwnerCreateIn(Input):
    """Every field is optional. Aadhaar and PAN are sent in full and only ever returned masked."""

    name: Name | None = None
    phone: Phone | None = None
    email: Email | None = None
    address: Address | None = None
    aadhaar_number: Aadhaar | None = None
    pan_number: Pan | None = None


class OwnerUpdateIn(OwnerCreateIn):
    """PATCH body: only the fields that are sent get changed. null clears a field."""


class OwnerOut(Schema):
    id: int
    vehicle_id: int
    name: str | None
    phone: str | None
    email: str | None
    address: str | None
    aadhaar_masked: str | None
    pan_masked: str | None
    updated_at: datetime
