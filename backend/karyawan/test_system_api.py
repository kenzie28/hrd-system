from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from karyawan.models import Karyawan

URL = '/api/system/karyawan/'


@override_settings(SYSTEM_API_KEY='sys-key', API_KEY='')
class SystemKaryawanApiTests(TestCase):
    def setUp(self):
        Karyawan.objects.create(karyawan_id='0000003', nama='Kenzie', level=3)
        Karyawan.objects.create(karyawan_id='0000011', nama='Budi', level=1)
        Karyawan.objects.create(
            karyawan_id='0000012', nama='Sari', level=1,
            tanggal_keluar=timezone.localdate() - timedelta(days=1),
        )
        self.client = APIClient()

    def get(self, query='', key='sys-key'):
        headers = {'HTTP_X_SYSTEM_KEY': key} if key is not None else {}
        return self.client.get(URL + query, **headers)

    def test_names_by_id(self):
        response = self.get('?ids=0000012,0000003,0000099')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['karyawan'], [
            {'karyawan_id': '0000003', 'nama': 'Kenzie', 'aktif': True},
            {'karyawan_id': '0000012', 'nama': 'Sari', 'aktif': False},
        ])

    def test_all_active_without_ids(self):
        ids = [row['karyawan_id'] for row in self.get().json()['karyawan']]
        self.assertEqual(ids, ['0000003', '0000011'])

    def test_only_name_fields(self):
        row = self.get('?ids=0000003').json()['karyawan'][0]
        self.assertEqual(set(row), {'karyawan_id', 'nama', 'aktif'})

    def test_bad_ids(self):
        self.assertEqual(self.get('?ids=12,abc').status_code, 400)

    def test_key_required(self):
        self.assertEqual(self.get(key=None).status_code, 401)
        self.assertEqual(self.get(key='wrong').status_code, 401)

    @override_settings(SYSTEM_API_KEY='')
    def test_disabled_without_key_setting(self):
        self.assertEqual(self.get(key='').status_code, 403)

    @override_settings(API_KEY='frontend-key')
    def test_frontend_api_key_is_not_enough(self):
        response = self.client.get(URL, HTTP_X_API_KEY='frontend-key')
        self.assertEqual(response.status_code, 401)
