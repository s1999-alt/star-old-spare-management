from django.conf import settings
from django.db import models


class Attachment(models.Model):
    """A file kept in Backblaze B2 (photo, video, PDF, Word...). Only the link is stored here."""

    class Kind(models.TextChoices):
        IMAGE = 'image', 'Image'
        VIDEO = 'video', 'Video'
        PDF = 'pdf', 'PDF'
        DOCUMENT = 'document', 'Document'  # Word, Excel, text
        OTHER = 'other', 'Other'

    class Category(models.TextChoices):
        VEHICLE = 'vehicle', 'Vehicle photo / video'
        CUT_PROOF = 'cut_proof', 'Cut proof'
        RC = 'rc', 'RC'
        ID_PROOF = 'id_proof', 'ID proof'  # Aadhaar / PAN
        OTHER = 'other', 'Other'

    vehicle = models.ForeignKey('vehicles.Vehicle', on_delete=models.CASCADE, related_name='attachments')
    kind = models.CharField(max_length=10, choices=Kind.choices)
    category = models.CharField(max_length=10, choices=Category.choices, default=Category.VEHICLE)

    url = models.URLField(max_length=1000)  # B2 link
    file_key = models.CharField(max_length=1000, blank=True, default='')  # path inside the B2 bucket
    name = models.CharField(max_length=255)  # original file name

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+', editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']  # newest first

    def __str__(self):
        return self.name
