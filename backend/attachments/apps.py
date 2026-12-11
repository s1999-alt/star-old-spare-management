from django.apps import AppConfig
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def verify_b2(options):
    """Raise unless the bucket can be reached with these credentials."""
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        client = boto3.client(
            's3',
            endpoint_url=options['endpoint_url'],
            region_name=options['region_name'],
            aws_access_key_id=options['access_key'],
            aws_secret_access_key=options['secret_key'],
            config=Config(connect_timeout=5, read_timeout=5, retries={'max_attempts': 2}),
        )
        client.head_bucket(Bucket=options['bucket_name'])
    except (BotoCoreError, ClientError, ValueError) as exc:  # ValueError: malformed endpoint
        raise ImproperlyConfigured(
            f'Cannot access B2 bucket "{options["bucket_name"]}". Check the B2_* settings. ({exc})'
        ) from exc


class AttachmentsConfig(AppConfig):
    name = 'attachments'

    def ready(self):
        if settings.USE_B2:
            verify_b2(settings.STORAGES['default']['OPTIONS'])
