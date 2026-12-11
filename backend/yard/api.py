from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404
from ninja import Router, Status
from ninja.pagination import PageNumberPagination, paginate

from accounts.auth import StaffAuth
from config.errors import FieldErrors

from .models import Godown
from .schemas import GodownCreateIn, GodownOut, GodownUpdateIn

router = Router(tags=['godowns'], auth=StaffAuth())


def active_godowns():
    return Godown.objects.filter(deleted_at__isnull=True)


@router.get('', response=list[GodownOut])
@paginate(PageNumberPagination, page_size=10)
def list_godowns(request, search: str = ''):
    """By name. Paged with ?page= and ?page_size=."""
    godowns = active_godowns()
    for word in search.split():
        godowns = godowns.filter(
            Q(name__icontains=word) | Q(address__icontains=word) | Q(manager_name__icontains=word)
        )
    return godowns.order_by('name', 'id')


@router.post('', response={201: GodownOut})
def create_godown(request, payload: GodownCreateIn):
    return Status(201, Godown.objects.create(**payload.dict()))


@router.get('{int:godown_id}/', response=GodownOut)
def get_godown(request, godown_id: int):
    return get_object_or_404(active_godowns(), pk=godown_id)


@router.patch('{int:godown_id}/', response=GodownOut)
def update_godown(request, godown_id: int, payload: GodownUpdateIn):
    godown = get_object_or_404(active_godowns(), pk=godown_id)
    for field, value in payload.dict(exclude_unset=True).items():
        setattr(godown, field, value)
    godown.save()
    return godown


@router.delete('{int:godown_id}/', response={204: None})
def delete_godown(request, godown_id: int):
    """Soft delete. Refused while active vehicles are still stored in it."""
    godown = get_object_or_404(active_godowns(), pk=godown_id)
    if godown.vehicles.filter(deleted_at__isnull=True).exists():
        raise FieldErrors({'non_field_errors': ['Move or remove this godown\'s vehicles first.']})
    godown.soft_delete(request.auth)
    return Status(204, None)
