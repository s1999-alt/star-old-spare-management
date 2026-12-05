from django.conf import settings
from django.db import models
from django.utils import timezone


class Godown(models.Model):
    name = models.CharField(max_length=120, null=True, blank=True)  # "Sector 4", or just "07"
    address = models.TextField(null=True, blank=True)
    manager_name = models.CharField(max_length=120, null=True, blank=True)
    manager_phone = models.CharField(max_length=20, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
        editable=False,
    )

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name or f'Godown #{self.pk}'

    def soft_delete(self, user):
        self.deleted_at = timezone.now()
        self.deleted_by = user
        self.save(update_fields=['deleted_at', 'deleted_by', 'updated_at'])
