from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.db import models


def _fernet():
    # Several keys are allowed: the first encrypts, all of them can decrypt (key rotation).
    return MultiFernet([Fernet(k) for k in settings.FIELD_ENCRYPTION_KEYS])


class EncryptedCharField(models.TextField):
    """Stores text encrypted with Fernet; Python code sees plain text.

    Fernet output is different every time, so you cannot filter or order by this field
    (filter(aadhaar_number='...') will never match). Use a separate last4 column for display.
    """

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if not value:
            return value
        return _fernet().encrypt(value.encode()).decode()

    def from_db_value(self, value, expression, connection):
        if not value:
            return value
        return _fernet().decrypt(value.encode()).decode()
