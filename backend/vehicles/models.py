import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .fields import EncryptedCharField

JOB_ID_OFFSET = 88000  # job ids look like SCR-88001


def _squash(value):
    """Trim and collapse inner whitespace; case is kept (CRDi, i20, WagonR)."""
    return re.sub(r'\s+', ' ', value or '').strip()


class VehicleDetailManager(models.Manager):
    def get_or_create_normalized(self, company, model, year, variant='', fuel_type=None):
        """Reuse an existing row ignoring case and spacing, else create one.

        Use this for manual entry and for the future registration-number lookup, so
        "HYUNDAI", "Hyundai " and "hyundai" all land on the same row.
        """
        company, model, variant = _squash(company), _squash(model), _squash(variant)
        found = self.filter(
            company__iexact=company, model__iexact=model, variant__iexact=variant, year=year
        ).first()
        if found:
            return found, False
        return self.create(company=company, model=model, variant=variant, year=year, fuel_type=fuel_type), True


class VehicleDetail(models.Model):
    """Catalog of make / model / year. Many vehicles share one row."""

    class Fuel(models.TextChoices):
        PETROL = 'petrol', 'Petrol'
        DIESEL = 'diesel', 'Diesel'
        CNG = 'cng', 'CNG'
        ELECTRIC = 'electric', 'Electric'
        HYBRID = 'hybrid', 'Hybrid'
        OTHER = 'other', 'Other'

    company = models.CharField(max_length=60)                       # Hyundai
    model = models.CharField(max_length=80)                         # Creta
    variant = models.CharField(max_length=80, blank=True, default='')  # 1.6 CRDi
    year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1950), MaxValueValidator(2100)]
    )
    fuel_type = models.CharField(max_length=10, choices=Fuel.choices, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    objects = VehicleDetailManager()

    class Meta:
        ordering = ['company', 'model', '-year', 'variant']
        constraints = [
            models.UniqueConstraint(
                Lower('company'), Lower('model'), Lower('variant'), 'year',
                name='unique_vehicle_detail_ci',
            ),
        ]
        indexes = [models.Index(fields=['company', 'model', 'year'])]

    def save(self, *args, **kwargs):
        self.company = _squash(self.company)
        self.model = _squash(self.model)
        self.variant = _squash(self.variant)
        super().save(*args, **kwargs)

    def __str__(self):
        return ' '.join(p for p in (str(self.year), self.company, self.model, self.variant) if p)


def normalize_registration(value):
    """'dl-03 cc 1904' -> 'DL03CC1904'"""
    return re.sub(r'[^A-Za-z0-9]', '', value or '').upper()


class Vehicle(models.Model):
    class CutType(models.TextChoices):
        FULL = 'full', 'Full cut'
        CHASSIS = 'chassis', 'Chassis cut'

    class Source(models.TextChoices):
        MANUAL = 'manual', 'Manual'
        RTO_API = 'rto_api', 'RTO API'

    job_id = models.CharField(max_length=20, unique=True, null=True, editable=False)  # SCR-88001

    # Identity
    registration_number = models.CharField(max_length=20)  # stored as DL03CC1904
    chassis_number = models.CharField(max_length=30, null=True, blank=True)  # VIN
    engine_number = models.CharField(max_length=30, null=True, blank=True)
    color = models.CharField(max_length=60, null=True, blank=True)

    # Make / model / year live in the catalog
    detail = models.ForeignKey(
        VehicleDetail, null=True, blank=True, on_delete=models.PROTECT, related_name='vehicles'
    )

    # Yard
    godown = models.ForeignKey(
        'yard.Godown', null=True, blank=True, on_delete=models.PROTECT, related_name='vehicles'
    )
    bay = models.CharField(max_length=80, null=True, blank=True)
    broker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
        limit_choices_to={'is_staff': False, 'is_superuser': False},
    )
    cut_type = models.CharField(max_length=10, choices=CutType.choices)
    status = models.CharField(max_length=60, default='Received')
    inward_at = models.DateTimeField(default=timezone.now)

    # Where the details came from (manual now, registration-number lookup later)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MANUAL)
    rto_fetched_at = models.DateTimeField(null=True, blank=True)

    # Audit and soft delete
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+', editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='+', editable=False,
    )

    class Meta:
        ordering = ['-inward_at']
        constraints = [
            # A soft-deleted vehicle does not block re-entering the same registration.
            models.UniqueConstraint(
                fields=['registration_number'],
                condition=Q(deleted_at__isnull=True),
                name='unique_active_registration',
            ),
        ]
        indexes = [models.Index(fields=['registration_number'])]

    def save(self, *args, **kwargs):
        self.registration_number = normalize_registration(self.registration_number)
        super().save(*args, **kwargs)
        if not self.job_id:
            self.job_id = f'SCR-{JOB_ID_OFFSET + self.pk}'
            type(self).objects.filter(pk=self.pk).update(job_id=self.job_id)

    @property
    def display_name(self):
        return str(self.detail) if self.detail else self.registration_number

    def soft_delete(self, user):
        self.deleted_at = timezone.now()
        self.deleted_by = user
        self.save(update_fields=['deleted_at', 'deleted_by', 'updated_at'])

    def __str__(self):
        return f'{self.job_id or "new"} · {self.registration_number}'


# ---------------------------------------------------------------- owner details

def clean_aadhaar(value):
    """'1234 5678 9012' -> '123456789012'; raises if it is not 12 digits."""
    digits = re.sub(r'\D', '', value or '')
    if len(digits) != 12:
        raise ValidationError('Aadhaar must be 12 digits.')
    return digits


def clean_pan(value):
    """'abcde1234f' -> 'ABCDE1234F'; raises if the format is wrong."""
    pan = re.sub(r'\s+', '', value or '').upper()
    if not re.fullmatch(r'[A-Z]{5}[0-9]{4}[A-Z]', pan):
        raise ValidationError('PAN must look like ABCDE1234F.')
    return pan


class OwnerDetails(models.Model):
    """The seller of a vehicle: contact details plus RC / Aadhaar / PAN numbers.

    Aadhaar and PAN are both optional: store one, both, or neither. The full numbers are
    encrypted at rest; the *_last4 columns exist only for masked display, so lists and API
    responses never need to decrypt anything.
    """

    vehicle = models.OneToOneField(Vehicle, on_delete=models.CASCADE, related_name='owner')

    name = models.CharField(max_length=120, null=True, blank=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    address = models.TextField(null=True, blank=True)

    aadhaar_number = EncryptedCharField(null=True, blank=True, validators=[clean_aadhaar])
    aadhaar_last4 = models.CharField(max_length=4, null=True, blank=True, editable=False)
    pan_number = EncryptedCharField(null=True, blank=True, validators=[clean_pan])
    pan_last4 = models.CharField(max_length=4, null=True, blank=True, editable=False)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'owner details'

    def save(self, *args, **kwargs):
        # Normalise, then keep the masked tail in sync. Blank values become NULL.
        self.name = _squash(self.name) or None
        self.phone = _squash(self.phone) or None
        self.email = (self.email or '').strip().lower() or None
        self.address = (self.address or '').strip() or None
        self.aadhaar_number = clean_aadhaar(self.aadhaar_number) if self.aadhaar_number else None
        self.pan_number = clean_pan(self.pan_number) if self.pan_number else None
        self.aadhaar_last4 = self.aadhaar_number[-4:] if self.aadhaar_number else None
        self.pan_last4 = self.pan_number[-4:] if self.pan_number else None
        super().save(*args, **kwargs)

    @property
    def aadhaar_masked(self):
        return f'XXXX XXXX {self.aadhaar_last4}' if self.aadhaar_last4 else None

    @property
    def pan_masked(self):
        return f'XXXXXX{self.pan_last4}' if self.pan_last4 else None

    def __str__(self):
        return self.name or f'Owner of {self.vehicle}'
