"""Upload, view and delete the files of a vehicle."""

import mimetypes
import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.shortcuts import get_object_or_404
from ninja import File, Form, Router, Status
from ninja.errors import HttpError
from ninja.files import UploadedFile

from accounts.auth import StaffAuth
from config.errors import FieldErrors
from vehicles.api import active_vehicles

from .models import Attachment
from .schemas import AttachmentOut

router = Router(tags=['attachments'], auth=StaffAuth())

Kind = Attachment.Kind

# Anything not listed is refused. HTML and SVG stay out because a browser runs scripts in them.
ALLOWED = {
    **dict.fromkeys(['jpg', 'jpeg', 'png', 'webp', 'gif', 'heic'], Kind.IMAGE),
    **dict.fromkeys(['mp4', 'mov', 'webm', 'mkv', 'avi', '3gp'], Kind.VIDEO),
    'pdf': Kind.PDF,
    **dict.fromkeys(['doc', 'docx', 'xls', 'xlsx', 'csv', 'txt'], Kind.DOCUMENT),
}


def vehicle_files(vehicle_id):
    """404 if the vehicle is missing or deleted."""
    return get_object_or_404(active_vehicles(), pk=vehicle_id).attachments.select_related('uploaded_by')


def present(request, attachment):
    """Attach a link that works now: B2 links are signed and expire."""
    url = default_storage.url(attachment.file_key) if attachment.file_key else attachment.url
    attachment.view_url = request.build_absolute_uri(url)
    return attachment


@router.get('{int:vehicle_id}/attachments/', response=list[AttachmentOut])
def list_attachments(
    request,
    vehicle_id: int,
    category: Attachment.Category | None = None,
    kind: Attachment.Kind | None = None,
):
    """Newest first."""
    filters = {'category': category, 'kind': kind}
    files = vehicle_files(vehicle_id).filter(**{k: v for k, v in filters.items() if v is not None})
    return [present(request, f) for f in files]


@router.post('{int:vehicle_id}/attachments/', response={201: AttachmentOut})
def upload_attachment(
    request,
    vehicle_id: int,
    file: UploadedFile = File(...),
    category: Attachment.Category = Form(Attachment.Category.VEHICLE),
):
    """One file per request, sent as multipart/form-data."""
    vehicle = get_object_or_404(active_vehicles(), pk=vehicle_id)

    name = PurePath(file.name).name
    extension = PurePath(name).suffix.lower().lstrip('.')
    if extension not in ALLOWED:
        raise FieldErrors({'file': [f'This file type is not allowed. Use: {", ".join(sorted(ALLOWED))}.']})
    if file.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise FieldErrors({'file': [f'The file is larger than {settings.MAX_UPLOAD_MB} MB.']})

    # The client's content type is not trusted; it decides how a browser opens the file.
    file.content_type = mimetypes.guess_type(f'x.{extension}')[0] or 'application/octet-stream'
    key = default_storage.save(f'vehicles/{vehicle.job_id}/{uuid.uuid4().hex}.{extension}', file)
    try:
        attachment = Attachment.objects.create(
            vehicle=vehicle,
            kind=ALLOWED[extension],
            category=category,
            url=default_storage.url(key).split('?')[0],  # without the expiring signature
            file_key=key,
            name=name[-255:],
            uploaded_by=request.auth,
        )
    except Exception:
        default_storage.delete(key)
        raise
    return Status(201, present(request, attachment))


@router.get('{int:vehicle_id}/attachments/{int:attachment_id}/', response=AttachmentOut)
def get_attachment(request, vehicle_id: int, attachment_id: int):
    return present(request, get_object_or_404(vehicle_files(vehicle_id), pk=attachment_id))


@router.delete('{int:vehicle_id}/attachments/{int:attachment_id}/', response={204: None})
def delete_attachment(request, vehicle_id: int, attachment_id: int):
    """Permanent: removes the record and the stored file."""
    attachment = get_object_or_404(vehicle_files(vehicle_id), pk=attachment_id)
    if attachment.uploaded_by_id != request.auth.pk and not request.auth.is_superuser:
        raise HttpError(403, 'Only the uploader or a super admin can delete this file.')
    # If the storage fails, the record is kept so the delete can be retried.
    with transaction.atomic():
        key = attachment.file_key
        attachment.delete()
        if key:
            default_storage.delete(key)
    return Status(204, None)
