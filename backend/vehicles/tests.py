from datetime import datetime, timezone as dt_timezone

from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from .models import OwnerDetails, Vehicle, VehicleDetail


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
