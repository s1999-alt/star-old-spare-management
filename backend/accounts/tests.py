from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

User = get_user_model()
PASSWORD = 'S3cure-pass-91'
JSON = 'application/json'


class AuthTests(TestCase):
    def setUp(self):
        cache.clear()  # reset the login throttle between tests
        self.admin = User.objects.create_superuser('Admin@Star.com', PASSWORD, name='Admin')
        self.staff = User.objects.create_user('staff@star.com', PASSWORD, name='Staff', is_staff=True)
        self.plain = User.objects.create_user('user@star.com', PASSWORD, name='User')

    def post(self, url, data):
        return self.client.post(url, data, content_type=JSON)

    def patch(self, url, data):
        return self.client.patch(url, data, content_type=JSON)

    def login(self, email, password=PASSWORD):
        return self.post('/api/auth/login/', {'email': email, 'password': password})

    def use_token(self, access):
        self.client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {access}'

    def auth(self, email):
        self.use_token(self.login(email).json()['access'])

    def test_flags(self):
        self.assertTrue(self.admin.is_superuser and self.admin.is_staff)
        self.assertEqual(self.admin.email, 'admin@star.com')
        self.assertEqual(self.staff.role, 'Staff')
        self.assertEqual(self.plain.role, 'User')

    def test_login_returns_tokens_and_user(self):
        res = self.login('ADMIN@star.com')  # case-insensitive
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.json())
        self.assertIn('refresh', res.json())
        self.assertEqual(res.json()['user']['role'], 'Super Admin')

    def test_bad_password_rejected(self):
        self.assertEqual(self.login('admin@star.com', 'wrong').status_code, 401)

    def test_inactive_user_rejected(self):
        self.plain.is_active = False
        self.plain.save()
        self.assertEqual(self.login('user@star.com').status_code, 401)

    def test_login_is_throttled(self):
        for _ in range(10):
            self.assertEqual(self.login('user@star.com', 'wrong').status_code, 401)
        self.assertEqual(self.login('user@star.com').status_code, 429)

    def test_me_requires_auth(self):
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
        self.auth('user@star.com')
        res = self.client.get('/api/auth/me/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['email'], 'user@star.com')

    def test_bad_access_token_rejected(self):
        self.use_token('nonsense')
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)

    def test_deactivated_user_loses_access(self):
        tokens = self.login('user@star.com').json()
        self.plain.is_active = False
        self.plain.save()
        self.use_token(tokens['access'])
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
        res = self.post('/api/auth/refresh/', {'refresh': tokens['refresh']})
        self.assertEqual(res.status_code, 401)

    def test_refresh_and_logout_blacklists(self):
        res = self.login('user@star.com')
        old_refresh = res.json()['refresh']
        rotated = self.post('/api/auth/refresh/', {'refresh': old_refresh})
        self.assertEqual(rotated.status_code, 200)
        # Rotation blacklists the token that was just used.
        self.assertEqual(self.post('/api/auth/refresh/', {'refresh': old_refresh}).status_code, 401)

        new_refresh = rotated.json()['refresh']
        self.use_token(res.json()['access'])
        self.assertEqual(self.post('/api/auth/logout/', {'refresh': new_refresh}).status_code, 204)
        self.assertEqual(self.post('/api/auth/refresh/', {'refresh': new_refresh}).status_code, 401)

    def test_only_super_admin_manages_users(self):
        self.auth('staff@star.com')
        self.assertEqual(self.client.get('/api/auth/users/').status_code, 403)
        self.auth('admin@star.com')
        self.assertEqual(self.client.get('/api/auth/users/').status_code, 200)

    def test_create_staff_and_superadmin(self):
        self.auth('admin@star.com')
        res = self.post('/api/auth/users/', {
            'email': 'New@Star.com', 'name': 'New', 'password': PASSWORD, 'is_staff': True,
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['email'], 'new@star.com')
        self.assertEqual(res.json()['role'], 'Staff')

        res = self.post('/api/auth/users/', {
            'email': 'boss@star.com', 'name': 'Boss', 'password': PASSWORD, 'is_superuser': True,
        })
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.json()['is_staff'])  # super admin implies staff
        self.assertEqual(res.json()['role'], 'Super Admin')

    def test_broker_is_plain_user_without_login(self):
        self.auth('admin@star.com')
        res = self.post('/api/auth/users/', {
            'email': 'ramesh@broker.com', 'name': 'Ramesh Patel', 'phone': '98201 33421', 'location': 'Delhi NCR',
        })
        self.assertEqual(res.status_code, 201)
        self.assertFalse(res.json()['is_staff'])
        self.assertFalse(res.json()['is_superuser'])
        self.assertEqual(res.json()['role'], 'User')
        self.assertFalse(User.objects.get(email='ramesh@broker.com').has_usable_password())
        self.assertEqual(self.login('ramesh@broker.com', 'anything-123').status_code, 401)

        brokers = self.client.get('/api/auth/users/?is_staff=false&is_superuser=false')
        emails = {u['email'] for u in brokers.json()}
        self.assertIn('ramesh@broker.com', emails)
        self.assertNotIn('admin@star.com', emails)
        self.assertNotIn('staff@star.com', emails)

    def test_staff_requires_password(self):
        self.auth('admin@star.com')
        res = self.post('/api/auth/users/', {'email': 's2@star.com', 'name': 'S', 'is_staff': True})
        self.assertEqual(res.status_code, 400)

    def test_duplicate_email_and_weak_password(self):
        self.auth('admin@star.com')
        dup = self.post('/api/auth/users/', {'email': 'USER@star.com', 'name': 'X', 'password': PASSWORD})
        self.assertEqual(dup.status_code, 400)
        weak = self.post('/api/auth/users/', {'email': 'w@star.com', 'name': 'W', 'password': '1234'})
        self.assertEqual(weak.status_code, 400)

    def test_invalid_input_is_400_by_field(self):
        self.auth('admin@star.com')
        res = self.post('/api/auth/users/', {'email': 'nope'})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.json()), {'email', 'name'})

    def test_patch_changes_only_sent_fields(self):
        self.auth('admin@star.com')
        url = f'/api/auth/users/{self.plain.id}/'
        res = self.patch(url, {'phone': '12345', 'email': 'x@x.com'})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['phone'], '12345')
        self.assertEqual(res.json()['name'], 'User')
        self.assertEqual(res.json()['email'], 'user@star.com')  # not editable
        res = self.patch(url, {'name': None})
        self.assertEqual(res.status_code, 400)
        self.assertIn('name', res.json())

    def test_cannot_demote_or_deactivate_self(self):
        self.auth('admin@star.com')
        res = self.patch(f'/api/auth/users/{self.admin.id}/', {'is_superuser': False})
        self.assertEqual(res.status_code, 400)
        res = self.patch(f'/api/auth/users/{self.admin.id}/', {'is_active': False})
        self.assertEqual(res.status_code, 400)
