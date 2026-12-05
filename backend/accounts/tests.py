from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

User = get_user_model()
PASSWORD = 'S3cure-pass-91'


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()  # reset the login throttle between tests
        self.admin = User.objects.create_superuser('Admin@Star.com', PASSWORD, name='Admin')
        self.staff = User.objects.create_user('staff@star.com', PASSWORD, name='Staff', is_staff=True)
        self.plain = User.objects.create_user('user@star.com', PASSWORD, name='User')

    def login(self, email, password=PASSWORD):
        return self.client.post('/api/auth/login/', {'email': email, 'password': password}, format='json')

    def auth(self, email):
        res = self.login(email)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_flags(self):
        self.assertTrue(self.admin.is_superuser and self.admin.is_staff)
        self.assertEqual(self.admin.email, 'admin@star.com')
        self.assertEqual(self.staff.role, 'Staff')
        self.assertEqual(self.plain.role, 'User')

    def test_login_returns_tokens_and_user(self):
        res = self.login('ADMIN@star.com')  # case-insensitive
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.data)
        self.assertIn('refresh', res.data)
        self.assertEqual(res.data['user']['role'], 'Super Admin')

    def test_bad_password_rejected(self):
        self.assertEqual(self.login('admin@star.com', 'wrong').status_code, 401)

    def test_inactive_user_rejected(self):
        self.plain.is_active = False
        self.plain.save()
        self.assertEqual(self.login('user@star.com').status_code, 401)

    def test_me_requires_auth(self):
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
        self.auth('user@star.com')
        res = self.client.get('/api/auth/me/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['email'], 'user@star.com')

    def test_refresh_and_logout_blacklists(self):
        res = self.login('user@star.com')
        old_refresh = res.data['refresh']
        rotated = self.client.post('/api/auth/refresh/', {'refresh': old_refresh}, format='json')
        self.assertEqual(rotated.status_code, 200)
        # Rotation blacklists the token that was just used.
        self.assertEqual(self.client.post('/api/auth/refresh/', {'refresh': old_refresh}, format='json').status_code, 401)

        new_refresh = rotated.data['refresh']
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        self.assertEqual(self.client.post('/api/auth/logout/', {'refresh': new_refresh}, format='json').status_code, 204)
        self.assertEqual(self.client.post('/api/auth/refresh/', {'refresh': new_refresh}, format='json').status_code, 401)

    def test_only_super_admin_manages_users(self):
        self.auth('staff@star.com')
        self.assertEqual(self.client.get('/api/auth/users/').status_code, 403)
        self.auth('admin@star.com')
        self.assertEqual(self.client.get('/api/auth/users/').status_code, 200)

    def test_create_staff_and_superadmin(self):
        self.auth('admin@star.com')
        res = self.client.post('/api/auth/users/', {
            'email': 'New@Star.com', 'name': 'New', 'password': PASSWORD, 'is_staff': True,
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['email'], 'new@star.com')
        self.assertEqual(res.data['role'], 'Staff')

        res = self.client.post('/api/auth/users/', {
            'email': 'boss@star.com', 'name': 'Boss', 'password': PASSWORD, 'is_superuser': True,
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['is_staff'])  # super admin implies staff
        self.assertEqual(res.data['role'], 'Super Admin')

    def test_broker_is_plain_user_without_login(self):
        self.auth('admin@star.com')
        res = self.client.post('/api/auth/users/', {
            'email': 'ramesh@broker.com', 'name': 'Ramesh Patel', 'phone': '98201 33421', 'location': 'Delhi NCR',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertFalse(res.data['is_staff'])
        self.assertFalse(res.data['is_superuser'])
        self.assertEqual(res.data['role'], 'User')
        self.assertFalse(User.objects.get(email='ramesh@broker.com').has_usable_password())
        self.assertEqual(self.login('ramesh@broker.com', 'anything-123').status_code, 401)

        brokers = self.client.get('/api/auth/users/?is_staff=false&is_superuser=false')
        emails = {u['email'] for u in brokers.data['results'] if 'results' in brokers.data} \
            if isinstance(brokers.data, dict) else {u['email'] for u in brokers.data}
        self.assertIn('ramesh@broker.com', emails)
        self.assertNotIn('admin@star.com', emails)
        self.assertNotIn('staff@star.com', emails)

    def test_staff_requires_password(self):
        self.auth('admin@star.com')
        res = self.client.post('/api/auth/users/', {'email': 's2@star.com', 'name': 'S', 'is_staff': True}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_duplicate_email_and_weak_password(self):
        self.auth('admin@star.com')
        dup = self.client.post('/api/auth/users/', {'email': 'USER@star.com', 'name': 'X', 'password': PASSWORD}, format='json')
        self.assertEqual(dup.status_code, 400)
        weak = self.client.post('/api/auth/users/', {'email': 'w@star.com', 'name': 'W', 'password': '1234'}, format='json')
        self.assertEqual(weak.status_code, 400)

    def test_cannot_demote_or_deactivate_self(self):
        self.auth('admin@star.com')
        res = self.client.patch(f'/api/auth/users/{self.admin.id}/', {'is_superuser': False}, format='json')
        self.assertEqual(res.status_code, 400)
        res = self.client.patch(f'/api/auth/users/{self.admin.id}/', {'is_active': False}, format='json')
        self.assertEqual(res.status_code, 400)
