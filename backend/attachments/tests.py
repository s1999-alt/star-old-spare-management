from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from ninja_jwt.tokens import AccessToken

from vehicles.models import Vehicle

from .models import Attachment

User = get_user_model()


# In memory, so tests never touch B2 or backend/media.
@override_settings(
    STORAGES={
        'default': {'BACKEND': 'django.core.files.storage.InMemoryStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    },
    MAX_UPLOAD_MB=1,
)
class AttachmentApiTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('a@star.com', name='Asha', is_staff=True)
        self.other = User.objects.create_user('o@star.com', name='Om', is_staff=True)
        self.vehicle = Vehicle.objects.create(registration_number='A1')
        self.url = f'/api/vehicles/{self.vehicle.pk}/attachments/'
        self.use(self.staff)

    def use(self, user):
        self.client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {AccessToken.for_user(user)}'

    def upload(self, name='car.JPG', content=b'data', **data):
        return self.client.post(self.url, {'file': SimpleUploadedFile(name, content), **data})

    def test_upload_view_and_delete(self):
        res = self.upload()
        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        self.assertEqual((body['name'], body['kind'], body['category']), ('car.JPG', 'image', 'vehicle'))
        key = Attachment.objects.get().file_key
        self.assertRegex(key, rf'^vehicles/{self.vehicle.job_id}/[0-9a-f]{{32}}\.jpg$')
        self.assertEqual(body['url'], f'http://testserver/media/{key}')
        url = f"{self.url}{body['id']}/"
        self.assertEqual(self.client.get(url).json(), body)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(default_storage.exists(key))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_list_filters_by_category_and_kind(self):
        self.upload()
        self.upload('rc.pdf', category='rc')

        def names(query):
            return [f['name'] for f in self.client.get(self.url + query).json()]

        self.assertEqual(names(''), ['rc.pdf', 'car.JPG'])
        self.assertEqual(names('?category=rc'), ['rc.pdf'])
        self.assertEqual(names('?kind=image'), ['car.JPG'])

    def test_bad_uploads_rejected(self):
        for res in (
            self.upload('page.html'),
            self.upload('noextension'),
            self.upload(content=b'x' * (1024 * 1024 + 1)),
            self.upload(category='nope'),
            self.client.post(self.url, {}),
        ):
            self.assertEqual(res.status_code, 400, res.content)
        self.assertFalse(Attachment.objects.exists())

    def test_only_uploader_or_super_admin_deletes(self):
        url = f"{self.url}{self.upload().json()['id']}/"
        self.use(self.other)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.use(User.objects.create_superuser('admin@star.com', name='Admin'))
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_access_and_deleted_vehicle(self):
        self.use(User.objects.create_user('b@broker.com', name='Broker'))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.use(self.staff)
        self.vehicle.soft_delete(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.upload().status_code, 404)
