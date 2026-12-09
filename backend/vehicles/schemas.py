from datetime import datetime
from typing import Annotated

from django.utils import timezone
from ninja import Schema
from pydantic import AfterValidator, Field, StringConstraints

from accounts.schemas import Input

from .models import Vehicle, VehicleDetail, normalize_registration
from .owner_schemas import OwnerCreateIn, OwnerOut, OwnerUpdateIn


def _registration(value: str) -> str:
    value = normalize_registration(value)
    if not value:
        raise ValueError('Enter a registration number.')
    return value


def _squash(value: str) -> str:
    return ' '.join(value.split())


def _blank_to_none(value: str) -> str | None:
    return value or None


def _aware(value: datetime) -> datetime:
    # A time sent without an offset is taken to be in the server's TIME_ZONE.
    return timezone.make_aware(value) if timezone.is_naive(value) else value


Registration = Annotated[str, StringConstraints(max_length=20), AfterValidator(_registration)]
VehicleNumber = Annotated[str, StringConstraints(max_length=30), AfterValidator(_blank_to_none)]
Color = Annotated[str, StringConstraints(max_length=60), AfterValidator(_blank_to_none)]
StatusText = Annotated[str, StringConstraints(min_length=1, max_length=60)]
Company = Annotated[str, AfterValidator(_squash), StringConstraints(min_length=1, max_length=60)]
ModelName = Annotated[str, AfterValidator(_squash), StringConstraints(min_length=1, max_length=80)]
Variant = Annotated[str, AfterValidator(_squash), StringConstraints(max_length=80)]
InwardAt = Annotated[datetime, AfterValidator(_aware)]


class DetailIn(Input):
    """Make / model / year. An existing catalog entry is reused, ignoring case."""

    company: Company
    model: ModelName
    year: int = Field(ge=1950, le=2100)
    variant: Variant = ''
    fuel_type: VehicleDetail.Fuel | None = None


class VehicleCreateIn(Input):
    registration_number: Registration
    chassis_number: VehicleNumber | None = None
    engine_number: VehicleNumber | None = None
    color: Color | None = None
    detail: DetailIn | None = None
    owner: OwnerCreateIn | None = None
    godown_id: int | None = None
    broker_id: int | None = None
    cut_type: Vehicle.CutType | None = None
    status: StatusText = 'Received'
    inward_at: InwardAt = Field(default_factory=timezone.now)


class VehicleUpdateIn(Input):
    """PATCH body: only the fields that are sent get changed. null clears an optional field."""

    registration_number: Registration = None
    chassis_number: VehicleNumber | None = None
    engine_number: VehicleNumber | None = None
    color: Color | None = None
    detail: DetailIn | None = None
    # Only the owner fields that are sent change; null removes the owner record.
    owner: OwnerUpdateIn | None = None
    godown_id: int | None = None
    broker_id: int | None = None
    cut_type: Vehicle.CutType | None = None
    status: StatusText = None
    inward_at: InwardAt = None


class NoteIn(Input):
    """Body for both adding and editing a note."""

    text: Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class AuthorRef(Schema):
    id: int
    name: str


class NoteOut(Schema):
    id: int
    text: str
    author: AuthorRef | None
    created_at: datetime


class DetailOut(Schema):
    id: int
    company: str
    model: str
    variant: str
    year: int
    fuel_type: str | None


class GodownRef(Schema):
    id: int
    name: str | None


class BrokerRef(Schema):
    id: int
    name: str
    phone: str | None


class VehicleOut(Schema):
    id: int
    job_id: str
    display_name: str
    registration_number: str
    chassis_number: str | None
    engine_number: str | None
    color: str | None
    detail: DetailOut | None
    owner: OwnerOut | None = None
    godown: GodownRef | None
    broker: BrokerRef | None
    cut_type: str | None
    status: str
    inward_at: datetime
    source: str
    created_at: datetime
    updated_at: datetime
