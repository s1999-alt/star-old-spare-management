from datetime import datetime, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone
from ninja_jwt.tokens import AccessToken

from yard.models import Godown

from .models import OwnerDetails, Vehicle, VehicleDetail, VehicleNote

User = get_user_model()


class OwnerDetailsTests(TestCase):
    def setUp(self):
        self.vehicle = Vehicle.objects.create(registration_number='DL03CC1904', cut_type='full')

    def test_contact_fields_are_normalised_and_optional(self):
        o = OwnerDetails.objects.create(
            vehicle=self.vehicle, name='Ramesh Patel', phone='98201 33421',
            email=' Ramesh@Example.COM ', address='  Plot 22, Delhi ',
        )
        self.assertEqual(o.name, 'Ramesh Patel')
        self.assertEqual(o.email, 'ramesh@example.com')
        self.assertEqual(o.address, 'Plot 22, Delhi')
        empty = OwnerDetails.objects.create(
            vehicle=Vehicle.objects.create(registration_number='MH12DE4412', cut_type='full'),
            name='', email='',
        )
        self.assertIsNone(empty.name)
        self.assertIsNone(empty.email)

    def test_aadhaar_only_pan_only_or_both(self):
        o = OwnerDetails.objects.create(vehicle=self.vehicle, aadhaar_number='1234 5678 9012')
        self.assertEqual(o.aadhaar_number, '123456789012')
        self.assertEqual(o.aadhaar_masked, 'XXXX XXXX 9012')
        self.assertIsNone(o.pan_number)
        self.assertIsNone(o.pan_masked)

        o.pan_number = 'abcde1234f'
        o.save()
        o.refresh_from_db()
        self.assertEqual(o.pan_number, 'ABCDE1234F')
        self.assertEqual(o.pan_masked, 'XXXXXX234F')
        self.assertEqual(o.aadhaar_number, '123456789012')  # decrypts back

    def test_numbers_are_stored_encrypted(self):
        OwnerDetails.objects.create(vehicle=self.vehicle, aadhaar_number='123456789012', pan_number='ABCDE1234F')
        with connection.cursor() as cur:
            cur.execute('SELECT aadhaar_number, pan_number FROM vehicles_ownerdetails')
            raw_aadhaar, raw_pan = cur.fetchone()
        self.assertNotIn('123456789012', raw_aadhaar)
        self.assertNotIn('ABCDE1234F', raw_pan)

    def test_bad_ids_rejected(self):
        for field, value in (('aadhaar_number', '1234'), ('pan_number', 'NOTAPAN')):
            with self.assertRaises(Exception):
                OwnerDetails.objects.create(vehicle=self.vehicle, **{field: value})


class VehicleDetailTests(TestCase):
    def test_get_or_create_ignores_case(self):
        a, created_a = VehicleDetail.objects.get_or_create_normalized('Hyundai', 'Creta', 2016, '1.6 CRDi')
        b, created_b = VehicleDetail.objects.get_or_create_normalized('HYUNDAI', 'creta', 2016, '1.6 crdi')
        self.assertTrue(created_a)
        self.assertFalse(created_b)
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(a.variant, '1.6 CRDi')  # first spelling is kept

    def test_database_blocks_case_variant_duplicates(self):
        VehicleDetail.objects.create(company='Hyundai', model='Creta', year=2016)
        with self.assertRaises(IntegrityError), transaction.atomic():
            VehicleDetail.objects.create(company='hyundai', model='CRETA', year=2016)

    def test_same_model_other_year_is_separate(self):
        VehicleDetail.objects.create(company='Hyundai', model='Creta', year=2016)
        VehicleDetail.objects.create(company='Hyundai', model='Creta', year=2018)
        self.assertEqual(VehicleDetail.objects.filter(model='Creta').count(), 2)


class VehicleTests(TestCase):
    def setUp(self):
        self.detail = VehicleDetail.objects.create(company='Hyundai', model='Creta', year=2016)

    def test_registration_normalised_and_job_id_generated(self):
        v = Vehicle.objects.create(registration_number='dl-03 cc 1904', cut_type='full', detail=self.detail)
        self.assertEqual(v.registration_number, 'DL03CC1904')
        job_id = f'SCR-{timezone.localtime(v.inward_at):%y%m}-001'
        self.assertEqual(v.job_id, job_id)
        v.refresh_from_db()
        self.assertEqual(v.job_id, job_id)
        self.assertEqual(v.display_name, '2016 Hyundai Creta')

    def test_job_number_restarts_each_month(self):
        def job_id(plate, month):
            return Vehicle.objects.create(
                registration_number=plate, cut_type='full',
                inward_at=datetime(2026, month, 15, tzinfo=dt_timezone.utc),
            ).job_id

        self.assertEqual(job_id('A1', 11), 'SCR-2611-001')
        self.assertEqual(job_id('B2', 11), 'SCR-2611-002')
        self.assertEqual(job_id('C3', 12), 'SCR-2612-001')

    def test_failed_save_does_not_use_up_a_number(self):
        first = Vehicle.objects.create(registration_number='A1', cut_type='full')
        duplicate = Vehicle(registration_number='A1', cut_type='full')
        with self.assertRaises(IntegrityError):
            duplicate.save()
        self.assertIsNone(duplicate.job_id)
        second = Vehicle.objects.create(registration_number='B2', cut_type='full')
        self.assertEqual(int(second.job_id[-3:]), int(first.job_id[-3:]) + 1)

    def test_active_registration_unique_but_deleted_can_return(self):
        v = Vehicle.objects.create(registration_number='DL03CC1904', cut_type='full')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Vehicle.objects.create(registration_number='dl 03 cc 1904', cut_type='chassis')
        v.soft_delete(user=None)
        again = Vehicle.objects.create(registration_number='DL03CC1904', cut_type='chassis')
        self.assertNotEqual(v.pk, again.pk)

    def test_filter_by_company_model_year(self):
        other = VehicleDetail.objects.create(company='Honda', model='City', year=2014)
        Vehicle.objects.create(registration_number='A1', cut_type='full', detail=self.detail)
        Vehicle.objects.create(registration_number='B2', cut_type='full', detail=other)
        qs = Vehicle.objects.filter(detail__company__iexact='hyundai', detail__year=2016)
        self.assertEqual([v.registration_number for v in qs], ['A1'])


class VehicleApiTests(TestCase):
    URL = '/api/vehicles/'

    def setUp(self):
        self.staff = User.objects.create_user('staff@star.com', name='Staff', is_staff=True)
        self.broker = User.objects.create_user('b@broker.com', name='Ramesh Patel')
        self.godown = Godown.objects.create(name='Sector 4')
        self.use(self.staff)

    def use(self, user):
        self.client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {AccessToken.for_user(user)}'

    def create(self, **data):
        data.setdefault('registration_number', 'DL-03-CC-1904')
        return self.client.post(self.URL, data, content_type='application/json')

    def patch(self, pk, data):
        return self.client.patch(f'{self.URL}{pk}/', data, content_type='application/json')

    def test_staff_only(self):
        self.use(self.broker)
        self.assertEqual(self.client.get(self.URL).status_code, 403)
        self.assertEqual(self.create().status_code, 403)
        del self.client.defaults['HTTP_AUTHORIZATION']
        self.assertEqual(self.client.get(self.URL).status_code, 401)

    def test_create_and_get(self):
        res = self.create(
            registration_number='dl-03 cc 1904', color='', godown_id=self.godown.id,
            broker_id=self.broker.id, inward_at='2026-11-15T11:23',  # no offset
            detail={'company': ' Hyundai ', 'model': 'Creta', 'year': 2016, 'fuel_type': 'diesel'},
        )
        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        self.assertEqual(body['registration_number'], 'DL03CC1904')
        self.assertEqual(body['job_id'], 'SCR-2611-001')
        self.assertEqual(body['display_name'], '2016 Hyundai Creta')
        self.assertEqual(body['status'], 'Received')
        self.assertIsNone(body['color'])
        self.assertEqual(body['godown'], {'id': self.godown.id, 'name': 'Sector 4'})
        self.assertEqual(body['broker']['name'], 'Ramesh Patel')
        self.assertEqual(Vehicle.objects.get().created_by, self.staff)
        self.assertEqual(self.client.get(f"{self.URL}{body['id']}/").json(), body)

    def test_invalid_input(self):
        self.godown.soft_delete(self.staff)
        res = self.create(godown_id=self.godown.id, broker_id=self.staff.id)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.json()), {'godown_id', 'broker_id'})
        for data in ({'registration_number': ' - '}, {'cut_type': 'half'}, {'status': ''},
                     {'detail': {'company': 'X', 'model': 'Y', 'year': 1800}}):
            self.assertEqual(self.create(**data).status_code, 400, data)
        self.assertFalse(Vehicle.objects.exists())

    def test_duplicate_registration(self):
        self.create()
        res = self.create(registration_number='dl03cc1904')
        self.assertEqual(res.status_code, 400)
        self.assertIn('registration_number', res.json())
        other = self.create(registration_number='A1').json()
        self.assertEqual(self.patch(other['id'], {'registration_number': 'DL03CC1904'}).status_code, 400)
        self.assertEqual(self.patch(other['id'], {'registration_number': 'a-1'}).status_code, 200)

    def test_patch_changes_only_sent_fields(self):
        pk = self.create(color='White', broker_id=self.broker.id).json()['id']
        self.broker.is_active = False
        self.broker.save()
        res = self.patch(pk, {
            'cut_type': 'full', 'broker_id': self.broker.id,  # unchanged broker is accepted
            'detail': {'company': 'Honda', 'model': 'City', 'year': 2014},
        })
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()['color'], 'White')
        self.assertEqual(res.json()['cut_type'], 'full')
        self.assertEqual(res.json()['detail']['variant'], '')

        res = self.patch(pk, {'detail': None, 'broker_id': None, 'color': None})
        self.assertEqual([res.json()[k] for k in ('detail', 'broker', 'color')], [None, None, None])
        for data in ({'status': None}, {'registration_number': None}, {'inward_at': None}):
            self.assertEqual(self.patch(pk, data).status_code, 400, data)

    def test_delete_is_soft(self):
        pk = self.create().json()['id']
        self.assertEqual(self.client.delete(f'{self.URL}{pk}/').status_code, 204)
        self.assertEqual(Vehicle.objects.get(pk=pk).deleted_by, self.staff)
        self.assertEqual(self.client.get(f'{self.URL}{pk}/').status_code, 404)
        self.assertEqual(self.patch(pk, {'color': 'Red'}).status_code, 404)
        self.assertEqual(self.client.delete(f'{self.URL}{pk}/').status_code, 404)
        self.assertEqual(self.client.get(self.URL).json()['count'], 0)
        self.assertEqual(self.create().status_code, 201)

    def test_list_search_filter_and_paging(self):
        self.create(color='White', godown_id=self.godown.id,
                    detail={'company': 'Hyundai', 'model': 'Creta', 'year': 2016})
        self.create(registration_number='MH12DE4412', cut_type='chassis')

        def found(query):
            res = self.client.get(self.URL + query)
            self.assertEqual(res.status_code, 200, res.content)
            return [v['registration_number'] for v in res.json()['items']]

        self.assertEqual(found(''), ['MH12DE4412', 'DL03CC1904'])
        self.assertEqual(found('?search=creta white'), ['DL03CC1904'])
        self.assertEqual(found('?search=mh-12'), ['MH12DE4412'])
        self.assertEqual(found('?search=@'), [])
        self.assertEqual(found(f'?godown_id={self.godown.id}'), ['DL03CC1904'])
        self.assertEqual(found('?cut_type=chassis'), ['MH12DE4412'])
        self.assertEqual(found('?page=2&page_size=1'), ['DL03CC1904'])


class NoteApiTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user('a@star.com', name='Asha', is_staff=True)
        self.other = User.objects.create_user('o@star.com', name='Om', is_staff=True)
        self.admin = User.objects.create_superuser('admin@star.com', name='Admin')
        self.vehicle = Vehicle.objects.create(registration_number='A1')
        self.url = f'/api/vehicles/{self.vehicle.pk}/notes/'
        self.use(self.author)

    def use(self, user):
        self.client.defaults['HTTP_AUTHORIZATION'] = f'Bearer {AccessToken.for_user(user)}'

    def add(self, text='Battery removed'):
        return self.client.post(self.url, {'text': text}, content_type='application/json')

    def patch(self, url, text):
        return self.client.patch(url, {'text': text}, content_type='application/json')

    def test_create_list_get_update_delete(self):
        res = self.add('  First  ')
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()['text'], 'First')
        self.assertEqual(res.json()['author'], {'id': self.author.pk, 'name': 'Asha'})
        url = f"{self.url}{res.json()['id']}/"
        self.add('Second')
        self.assertEqual([n['text'] for n in self.client.get(self.url).json()], ['Second', 'First'])
        self.assertEqual(self.client.get(url).json()['text'], 'First')
        self.assertEqual(self.patch(url, 'Edited').json()['text'], 'Edited')
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_blank_text_rejected(self):
        res = self.add('   ')
        self.assertEqual(res.status_code, 400)
        self.assertIn('text', res.json())

    def test_only_author_or_super_admin_changes_a_note(self):
        url = f"{self.url}{self.add().json()['id']}/"
        self.use(self.other)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.patch(url, 'x').status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.use(self.admin)
        res = self.patch(url, 'Fixed')
        self.assertEqual(res.json()['author']['name'], 'Asha')  # author is unchanged
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_note_must_belong_to_an_active_vehicle(self):
        note_id = self.add().json()['id']
        second = Vehicle.objects.create(registration_number='B2')
        self.assertEqual(self.client.get(f'/api/vehicles/{second.pk}/notes/{note_id}/').status_code, 404)
        self.vehicle.soft_delete(self.author)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.add().status_code, 404)
        self.assertEqual(self.client.delete(f'{self.url}{note_id}/').status_code, 404)
        self.assertTrue(VehicleNote.objects.filter(pk=note_id).exists())
