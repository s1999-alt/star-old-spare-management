from datetime import datetime
from typing import Annotated

from ninja import Schema
from pydantic import AfterValidator, StringConstraints

from accounts.schemas import Input


def _blank_to_none(value: str) -> str | None:
    return value or None


Name = Annotated[str, StringConstraints(max_length=120), AfterValidator(_blank_to_none)]
Address = Annotated[str, AfterValidator(_blank_to_none)]
Phone = Annotated[str, StringConstraints(max_length=20), AfterValidator(_blank_to_none)]


class GodownCreateIn(Input):
    name: Name | None = None
    address: Address | None = None
    manager_name: Name | None = None
    manager_phone: Phone | None = None


class GodownUpdateIn(GodownCreateIn):
    """PATCH body: only the fields that are sent get changed. null clears a field."""


class GodownOut(Schema):
    id: int
    name: str | None
    address: str | None
    manager_name: str | None
    manager_phone: str | None
    created_at: datetime
    updated_at: datetime
