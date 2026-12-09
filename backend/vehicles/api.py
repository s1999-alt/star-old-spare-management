from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from ninja import Router, Status
from ninja.errors import HttpError
from ninja.pagination import PageNumberPagination, paginate

from accounts.auth import StaffAuth
from config.errors import FieldErrors
from yard.models import Godown

from .models import OwnerDetails, Vehicle, VehicleDetail, VehicleNote, normalize_registration
from .schemas import NoteIn, NoteOut, VehicleCreateIn, VehicleOut, VehicleUpdateIn

User = get_user_model()

router = Router(tags=['vehicles'], auth=StaffAuth())

DUPLICATE = {'registration_number': ['A vehicle with this registration number already exists.']}


def active_vehicles():
    return Vehicle.objects.filter(deleted_at__isnull=True).select_related('detail', 'godown', 'broker', 'owner')


def check_changes(changes, vehicle=None):
    """Reject a duplicate registration, or a godown / broker that cannot be assigned.

    A value the vehicle already has is accepted, so re-sending it never fails.
    """
    errors = {}

    registration = changes.get('registration_number')
    if registration:
        others = active_vehicles().filter(registration_number=registration)
        if vehicle:
            others = others.exclude(pk=vehicle.pk)
        if others.exists():
            errors.update(DUPLICATE)

    godown_id = changes.get('godown_id')
    if godown_id is not None and godown_id != getattr(vehicle, 'godown_id', None):
        if not Godown.objects.filter(pk=godown_id, deleted_at__isnull=True).exists():
            errors['godown_id'] = ['Godown not found.']

    broker_id = changes.get('broker_id')
    if broker_id is not None and broker_id != getattr(vehicle, 'broker_id', None):
        brokers = User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
        if not brokers.filter(pk=broker_id).exists():
            errors['broker_id'] = ['Broker not found.']

    if errors:
        raise FieldErrors(errors)


def catalog_entry(data):
    if data is None:
        return None
    detail, _ = VehicleDetail.objects.get_or_create_normalized(**data)
    # Fill in a fuel type the catalog does not have yet; never overwrite one.
    if data['fuel_type'] and not detail.fuel_type:
        detail.fuel_type = data['fuel_type']
        detail.save(update_fields=['fuel_type'])
    return detail


def save_owner(vehicle, owner_changes):
    """None removes the owner record; a dict creates it or changes just those fields."""
    if owner_changes is None:
        OwnerDetails.objects.filter(vehicle=vehicle).delete()
        return
    owner, _ = OwnerDetails.objects.get_or_create(vehicle=vehicle)
    for field, value in owner_changes.items():
        setattr(owner, field, value)
    owner.save()


def save_vehicle(vehicle, changes):
    changes = dict(changes)
    has_owner = 'owner' in changes
    owner_changes = changes.pop('owner', None)
    try:
        # One transaction, so a failed save leaves no unused catalog entry behind.
        with transaction.atomic():
            if 'detail' in changes:
                changes['detail'] = catalog_entry(changes['detail'])
            for field, value in changes.items():
                setattr(vehicle, field, value)
            vehicle.save()
            if has_owner:
                save_owner(vehicle, owner_changes)
    except IntegrityError:
        # Another request took the registration after check_changes() ran.
        taken = active_vehicles().exclude(pk=vehicle.pk)
        if taken.filter(registration_number=vehicle.registration_number).exists():
            raise FieldErrors(DUPLICATE)
        raise
    return active_vehicles().get(pk=vehicle.pk)


@router.get('', response=list[VehicleOut])
@paginate(PageNumberPagination, page_size=10)
def list_vehicles(
    request,
    search: str = '',
    godown_id: int | None = None,
    broker_id: int | None = None,
    cut_type: Vehicle.CutType | None = None,
    status: str | None = None,
):
    """Newest inward first. Paged with ?page= and ?page_size=."""
    filters = {'godown_id': godown_id, 'broker_id': broker_id, 'cut_type': cut_type, 'status': status}
    vehicles = active_vehicles().filter(**{k: v for k, v in filters.items() if v is not None})

    # Every word must match something: "hyundai creta" or "creta white".
    for word in search.split():
        match = Q()
        for field in (
            'job_id', 'chassis_number', 'engine_number', 'color',
            'detail__company', 'detail__model', 'detail__variant', 'broker__name',
        ):
            match |= Q(**{f'{field}__icontains': word})
        # "DL-03" matches the stored form "DL03...".
        if registration := normalize_registration(word):
            match |= Q(registration_number__icontains=registration)
        vehicles = vehicles.filter(match)

    return vehicles.order_by('-inward_at', '-id')


@router.post('', response={201: VehicleOut})
def create_vehicle(request, payload: VehicleCreateIn):
    changes = payload.dict()
    check_changes(changes)
    return Status(201, save_vehicle(Vehicle(created_by=request.auth), changes))


@router.get('{int:vehicle_id}/', response=VehicleOut)
def get_vehicle(request, vehicle_id: int):
    return get_object_or_404(active_vehicles(), pk=vehicle_id)


@router.patch('{int:vehicle_id}/', response=VehicleOut)
def update_vehicle(request, vehicle_id: int, payload: VehicleUpdateIn):
    vehicle = get_object_or_404(active_vehicles(), pk=vehicle_id)
    changes = payload.dict(exclude_unset=True)
    # exclude_unset also drops defaults inside detail, so dump that one in full.
    if payload.detail is not None:
        changes['detail'] = payload.detail.dict()
    check_changes(changes, vehicle)
    return save_vehicle(vehicle, changes)


@router.delete('{int:vehicle_id}/', response={204: None})
def delete_vehicle(request, vehicle_id: int):
    """Soft delete: the record is kept, and its registration can be entered again."""
    get_object_or_404(active_vehicles(), pk=vehicle_id).soft_delete(request.auth)
    return Status(204, None)


# Notes. Any staff member can read and add them. Only the author or a super admin can
# change or remove one, so nobody's words are altered under their name.


def vehicle_notes(vehicle_id):
    """404 if the vehicle is missing or deleted."""
    vehicle = get_object_or_404(active_vehicles(), pk=vehicle_id)
    return vehicle.notes.select_related('author')


def own_note(request, vehicle_id, note_id):
    note = get_object_or_404(vehicle_notes(vehicle_id), pk=note_id)
    if note.author_id != request.auth.pk and not request.auth.is_superuser:
        raise HttpError(403, 'Only the author or a super admin can change this note.')
    return note


@router.get('{int:vehicle_id}/notes/', response=list[NoteOut])
def list_notes(request, vehicle_id: int):
    """Newest first."""
    return vehicle_notes(vehicle_id)


@router.post('{int:vehicle_id}/notes/', response={201: NoteOut})
def create_note(request, vehicle_id: int, payload: NoteIn):
    vehicle = get_object_or_404(active_vehicles(), pk=vehicle_id)
    note = VehicleNote.objects.create(vehicle=vehicle, author=request.auth, text=payload.text)
    return Status(201, note)


@router.get('{int:vehicle_id}/notes/{int:note_id}/', response=NoteOut)
def get_note(request, vehicle_id: int, note_id: int):
    return get_object_or_404(vehicle_notes(vehicle_id), pk=note_id)


@router.patch('{int:vehicle_id}/notes/{int:note_id}/', response=NoteOut)
def update_note(request, vehicle_id: int, note_id: int, payload: NoteIn):
    note = own_note(request, vehicle_id, note_id)
    note.text = payload.text
    note.save(update_fields=['text'])
    return note


@router.delete('{int:vehicle_id}/notes/{int:note_id}/', response={204: None})
def delete_note(request, vehicle_id: int, note_id: int):
    """Permanent: notes have no soft delete."""
    own_note(request, vehicle_id, note_id).delete()
    return Status(204, None)
