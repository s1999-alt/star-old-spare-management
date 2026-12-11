from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def get_by_natural_key(self, email):
        # Case-insensitive lookup so "Admin@x.com" and "admin@x.com" are the same login.
        return self.get(email__iexact=email)

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError('An email address is required.')
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault('is_staff', False)
        extra.setdefault('is_superuser', False)
        if extra['is_superuser']:
            extra['is_staff'] = True  # a super admin is always staff
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra['is_staff'] = True
        extra['is_superuser'] = True
        return self._create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """Login is by email + password.

    is_superuser -> super admin (can manage users)
    is_staff     -> staff (can use the Django admin / elevated app features)
    neither      -> regular user. Brokers are regular users: vehicles point at them.
                    A broker created without a password cannot log in.
    """

    email = models.EmailField(unique=True, max_length=254)
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, null=True, blank=True)
    location = models.CharField(max_length=120, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        ordering = ['name']

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def role(self) -> str:
        if self.is_superuser:
            return 'Super Admin'
        if self.is_staff:
            return 'Staff'
        return 'User'

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name

    def __str__(self):
        return self.email
