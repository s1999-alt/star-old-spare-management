"""The seller of a vehicle. One owner record per vehicle."""

from django.shortcuts import get_object_or_404
from ninja import Router, Status

from accounts.auth import StaffAuth
from config.errors import FieldErrors

from .api import active_vehicles
from .models import OwnerDetails
from .owner_schemas import OwnerCreateIn, OwnerOut, OwnerUpdateIn

router = Router(tags=['owner details'], auth=StaffAuth())


def vehicle_owner(vehicle_id):
    """404 if the vehicle is missing or deleted, or has no owner record yet."""
    vehicle = get_object_or_404(active_vehicles(), pk=vehicle_id)
    return get_object_or_404(OwnerDetails, vehicle=vehicle)


@router.post('{int:vehicle_id}/owner/', response={201: OwnerOut})
def create_owner(request, vehicle_id: int, payload: OwnerCreateIn):
    vehicle = get_object_or_404(active_vehicles(), pk=vehicle_id)
    if OwnerDetails.objects.filter(vehicle=vehicle).exists():
        raise FieldErrors({'non_field_errors': ['This vehicle already has owner details.']})
    return Status(201, OwnerDetails.objects.create(vehicle=vehicle, **payload.dict()))


@router.get('{int:vehicle_id}/owner/', response=OwnerOut)
def get_owner(request, vehicle_id: int):
    """Aadhaar and PAN come back masked."""
    return vehicle_owner(vehicle_id)


@router.patch('{int:vehicle_id}/owner/', response=OwnerOut)
def update_owner(request, vehicle_id: int, payload: OwnerUpdateIn):
    owner = vehicle_owner(vehicle_id)
    for field, value in payload.dict(exclude_unset=True).items():
        setattr(owner, field, value)
    owner.save()
    return owner


@router.delete('{int:vehicle_id}/owner/', response={204: None})
def delete_owner(request, vehicle_id: int):
    """Permanent: owner details have no soft delete."""
    vehicle_owner(vehicle_id).delete()
    return Status(204, None)
