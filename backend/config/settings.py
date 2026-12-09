"""
Django settings.

Everything that differs between machines, or is secret, comes from environment variables.
For local work they are read from backend/.env (never commit it). See env.example.
Real environment variables win over the file.
"""

import base64
import hashlib
from datetime import timedelta
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / '.env')


def all_or_nothing(*names):
    """True if every variable is set, False if none is. A partial set is a mistake."""
    missing = [name for name in names if not env(name, default='')]
    if len(missing) == len(names):
        return False
    if missing:
        raise ImproperlyConfigured(f'Incomplete settings, also set: {", ".join(missing)}')
    return True


# Core

SECRET_KEY = env('SECRET_KEY')  # also signs the JWTs
DEBUG = env.bool('DEBUG', default=False)
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=[])


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # third party
    'ninja',
    'ninja_jwt',
    'ninja_jwt.token_blacklist',
    'corsheaders',
    # local
    'accounts',
    'yard',
    'vehicles',
    'attachments',
]

AUTH_USER_MODEL = 'accounts.User'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database: USE_POSTGRES=True for PostgreSQL (needs the DB_* details), False for local SQLite.

if env.bool('USE_POSTGRES', default=False):
    if not all(env(name, default='') for name in ('DB_NAME', 'DB_USER', 'DB_PASSWORD')):
        raise ImproperlyConfigured('USE_POSTGRES=True needs DB_NAME, DB_USER and DB_PASSWORD.')
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': env('DB_NAME'),
            'USER': env('DB_USER'),
            'PASSWORD': env('DB_PASSWORD'),
            'HOST': env('DB_HOST', default='localhost'),
            'PORT': env.int('DB_PORT', default=5432),
            'CONN_MAX_AGE': 60,
            'CONN_HEALTH_CHECKS': True,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


# Cache. The login rate limit is counted here. The default is private to each process;
# use a shared cache when running several.

CACHES = {'default': env.cache('CACHE_URL', default='locmemcache://')}


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# Internationalization

LANGUAGE_CODE = 'en-us'
TIME_ZONE = env('TIME_ZONE', default='Asia/Kolkata')  # job IDs use the month in this zone
USE_I18N = True
USE_TZ = True


# Static files and uploads. Uploads stay in backend/media unless the B2_* details are set.
# Wrong B2 details stop the app at startup (see attachments/apps.py).

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'
MAX_UPLOAD_MB = env.int('MAX_UPLOAD_MB', default=100)

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

USE_B2 = all_or_nothing(
    'B2_BUCKET_NAME', 'B2_ENDPOINT_URL', 'B2_REGION', 'B2_KEY_ID', 'B2_APPLICATION_KEY'
)
if USE_B2:
    # Backblaze shows the endpoint without a scheme, but boto3 needs one.
    b2_endpoint = env('B2_ENDPOINT_URL')
    if '://' not in b2_endpoint:
        b2_endpoint = f'https://{b2_endpoint}'
    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': env('B2_BUCKET_NAME'),
            'endpoint_url': b2_endpoint,
            'region_name': env('B2_REGION'),
            'signature_version': 's3v4',  # the only one B2 accepts
            'access_key': env('B2_KEY_ID'),
            'secret_key': env('B2_APPLICATION_KEY'),
            'default_acl': None,
            'querystring_auth': True,  # private bucket: links are signed and expire
            'file_overwrite': False,
        },
    }


# Field encryption (Aadhaar / PAN numbers)
# SECRET_KEY is the encryption key. It is hashed only to get the format Fernet requires.
# CHANGE OR LOSE SECRET_KEY AND THE ENCRYPTED NUMBERS ARE UNRECOVERABLE.
# Keep a copy away from the DB backups.

FIELD_ENCRYPTION_KEYS = [base64.urlsafe_b64encode(hashlib.sha256(SECRET_KEY.encode()).digest()).decode()]


# JWT (django-ninja-jwt)

NINJA_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=env.int('JWT_ACCESS_MINUTES', default=30)),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=env.int('JWT_REFRESH_DAYS', default=7)),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
}

# Reverse proxies in front of Django. 0 ignores the X-Forwarded-For header, which clients
# can fake to get around the login rate limit.
NINJA_NUM_PROXIES = env.int('NUM_PROXIES', default=0)


# Cross-origin access for the frontend

CORS_ALLOWED_ORIGINS = env.list('CORS_ALLOWED_ORIGINS', default=[])
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])


# HTTPS. On by default whenever DEBUG is off.

SECURE_SSL_REDIRECT = env.bool('SECURE_SSL_REDIRECT', default=not DEBUG)
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = env.int('SECURE_HSTS_SECONDS', default=0 if DEBUG else 3600)
BEHIND_HTTPS_PROXY = not DEBUG  # production runs behind a proxy that handles HTTPS
if BEHIND_HTTPS_PROXY:
    # The proxy must set this header itself, replacing whatever the client sent.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


# Email: nothing sends mail yet, so messages are only printed to the console.

MAILERS = {'default': {'BACKEND': 'django.core.mail.backends.console.EmailBackend'}}


# Logging to the console

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': env('LOG_LEVEL', default='INFO')},
}
