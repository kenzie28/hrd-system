import csv
from datetime import date, time, timedelta
from io import BytesIO, StringIO

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from absensi.models import Absensi, Kehadiran, RekapAbsensi, StatusKehadiran
from cuti.models import Cuti, PermohonanCuti, StatusPermohonanCuti, TipeCuti
from dinas.models import Dinas
from gaji.models import Gaji
from kalender_bersama.models import Langganan, NotifikasiDismiss
from karyawan.models import Karyawan
from karyawan.services import import_karyawan_update_csv
from koreksi.models import Koreksi, TipeKoreksi
from obat.models import TunjanganObat
from lembur.models import PermohonanLembur, StatusPermohonanLembur
from liburan.models import Liburan
from lokasi.models import Lokasi
from shift.models import HariKerja, Shift
from state_manager.constants import STATE_MANAGER_PASSWORD
from state_manager.services import export_state_csv, import_state_csv


def _legacy_lembur_with_tipe(csv_text: str, extra_rows: list[list[str]]) -> str:
    """Old snapshot: permohonan_lembur still has tipe, and there is no dinas table."""
    csv_text = _without_table(csv_text, 'dinas')
    rows = list(csv.reader(StringIO(csv_text)))
    out = StringIO()
    writer = csv.writer(out, lineterminator='\n')
    in_lembur = False
    header_written = False
    for row in rows:
        if row and row[0] == '__table__':
            if in_lembur and header_written:
                for extra in extra_rows:
                    writer.writerow(extra)
            in_lembur = len(row) > 1 and row[1] == 'permohonan_lembur'
            header_written = False
            writer.writerow(row)
            continue
        if in_lembur and not header_written:
            writer.writerow([*row, 'tipe'])
            header_written = True
            continue
        if in_lembur:
            writer.writerow([*row, 'BIASA'])
            continue
        writer.writerow(row)
    if in_lembur and header_written:
        for extra in extra_rows:
            writer.writerow(extra)
    return out.getvalue()


def _without_column(csv_text: str, table: str, column: str) -> str:
    """Drop one column from a table section, as an older snapshot would."""
    rows = list(csv.reader(StringIO(csv_text)))
    out = StringIO()
    writer = csv.writer(out, lineterminator='\n')
    in_table = False
    column_index = None
    for row in rows:
        if row and row[0] == '__table__':
            in_table = len(row) > 1 and row[1] == table
            column_index = None
            writer.writerow(row)
            continue
        if in_table and column_index is None:
            column_index = row.index(column)
            writer.writerow([cell for index, cell in enumerate(row) if index != column_index])
            continue
        if in_table and column_index is not None:
            writer.writerow([cell for index, cell in enumerate(row) if index != column_index])
            continue
        writer.writerow(row)
    return out.getvalue()


def _with_karyawan_value(csv_text: str, column: str, value: str) -> str:
    """Set one column on karyawan 1000001 in a snapshot."""
    rows = list(csv.reader(StringIO(csv_text)))
    out = StringIO()
    writer = csv.writer(out, lineterminator='\n')
    in_table = False
    header = None
    for row in rows:
        if row and row[0] == '__table__':
            in_table = len(row) > 1 and row[1] == 'karyawan'
            header = None
        elif in_table and header is None:
            header = row
        elif in_table and row and row[0] == '1000001':
            row = list(row)
            row[header.index(column)] = value
        writer.writerow(row)
    return out.getvalue()


def _without_table(csv_text: str, table: str) -> str:
    """Drop one __table__ section, as an older snapshot would."""
    rows = list(csv.reader(StringIO(csv_text)))
    out = StringIO()
    writer = csv.writer(out, lineterminator='\n')
    skipping = False
    for row in rows:
        if row and row[0] == '__table__':
            skipping = len(row) > 1 and row[1] == table
        if skipping:
            continue
        writer.writerow(row)
    return out.getvalue()


class StateManagerApiTests(TestCase):
    def setUp(self):
        self.lokasi = Lokasi.objects.create(id='99', nama='Headquarters')
        self.admin = Karyawan.objects.create(
            karyawan_id='0000003',
            nama='Kenzie Mihardja',
            lokasi_kerja=self.lokasi,
            jabatan='Director',
            wilayah='',
            level=8,
            must_change_password=False,
            cuti_tahunan=10,
        )
        self.admin.refresh_from_db()
        self.worker = Karyawan.objects.create(
            karyawan_id='1000001',
            nama='Budi Santoso',
            lokasi_kerja=self.lokasi,
            jabatan='Staff',
            wilayah='JKT',
            level=1,
            must_change_password=True,
            cuti_tahunan=12,
        )
        self.worker.refresh_from_db()
        self.admin_password_hash = self.admin.user.password
        self.token = Token.objects.create(user=self.admin.user)

        Shift.objects.create(
            lokasi_kerja=self.lokasi,
            hari=HariKerja.SENIN,
            jam_masuk=time(8, 0),
            jam_keluar=time(17, 0),
        )
        Liburan.objects.create(nama='Tahun Baru', tanggal=date(2026, 1, 1))
        Absensi.objects.create(
            karyawan=self.worker,
            lokasi=self.lokasi,
            tanggal=date(2026, 3, 2),
            jam_masuk=time(8, 5),
            durasi=timedelta(hours=8, minutes=55),
        )
        self.pending_cuti = PermohonanCuti.objects.create(
            karyawan=self.worker,
            tipe=TipeCuti.TAHUNAN,
            alasan='Liburan keluarga',
            tanggal_mulai=date(2026, 4, 1),
            tanggal_selesai=date(2026, 4, 3),
            status=StatusPermohonanCuti.MENUNGGU_SUPERVISOR,
            supervisor=self.admin,
        )
        self.approved_cuti = PermohonanCuti.objects.create(
            karyawan=self.worker,
            tipe=TipeCuti.SAKIT,
            alasan='Flu',
            tanggal_mulai=date(2026, 2, 10),
            tanggal_selesai=date(2026, 2, 10),
            status=StatusPermohonanCuti.APPROVED,
            supervisor=self.admin,
            hrd_approver=self.admin,
        )
        Cuti.objects.create(permohonan=self.approved_cuti, tanggal=date(2026, 2, 10))
        Langganan.objects.create(subscriber=self.admin, target=self.worker)
        NotifikasiDismiss.objects.create(
            subscriber=self.admin, permohonan=self.approved_cuti
        )
        PermohonanLembur.objects.create(
            karyawan=self.worker,
            alasan='Closing bulan',
            tanggal=date(2026, 3, 15),
            status=StatusPermohonanLembur.MENUNGGU_HRD,
            supervisor=self.admin,
        )
        Dinas.objects.create(karyawan=self.worker, tanggal=date(2026, 3, 16))
        Koreksi.objects.create(
            karyawan=self.worker,
            tipe=TipeKoreksi.ABSENSI,
            nominal=-150_000,
            tanggal=date(2026, 2, 1),
            memo='Telat, dibatalkan\nbaris kedua',
        )
        TunjanganObat.objects.create(
            karyawan=self.worker,
            nominal=250_000,
            bulan=date(2026, 2, 1),
        )
        self.superuser = User.objects.create_superuser(
            username='djangoadmin',
            password='secret',
            email='admin@example.com',
        )

        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

    def test_export_requires_password(self):
        response = self.client.get('/api/admin/state/export/')
        self.assertEqual(response.status_code, 403)

        response = self.client.get(
            '/api/admin/state/export/', {'password': 'wrong'}
        )
        self.assertEqual(response.status_code, 403)

    def test_karyawan_export_requires_password(self):
        response = self.client.get('/api/admin/state/karyawan/export/')
        self.assertEqual(response.status_code, 403)

        response = self.client.get(
            '/api/admin/state/karyawan/export/', {'password': 'wrong'}
        )
        self.assertEqual(response.status_code, 403)

    def test_karyawan_export_lists_every_employee(self):
        response = self.client.get(
            '/api/admin/state/karyawan/export/',
            {'password': STATE_MANAGER_PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/csv', response['Content-Type'])
        self.assertIn('karyawan-', response['Content-Disposition'])
        body = response.content.decode('utf-8')
        lines = body.splitlines()
        self.assertEqual(
            lines[0],
            'karyawan_id,nama,level,jabatan,wilayah,lokasi_kerja,cuti_tahunan,status_k_tk,npwp,no_bpjs,no_kpj',
        )
        self.assertIn('0000003,Kenzie Mihardja,8,Director,,99,10', body)
        self.assertIn('1000001,Budi Santoso,1,Staff,JKT,99,12', body)
        self.assertEqual(len(lines), 3)
        self.assertNotIn(self.admin_password_hash, body)

    def test_karyawan_export_round_trips_through_update_import(self):
        response = self.client.get(
            '/api/admin/state/karyawan/export/',
            {'password': STATE_MANAGER_PASSWORD},
        )
        self.worker.nama = 'CHANGED'
        self.worker.cuti_tahunan = 1
        self.worker.lokasi_kerja = None
        self.worker.save()

        result = import_karyawan_update_csv(BytesIO(response.content))
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.updated, 2)
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.nama, 'Budi Santoso')
        self.assertEqual(self.worker.cuti_tahunan, 12)
        self.assertEqual(self.worker.lokasi_kerja_id, '99')

    def test_export_includes_pending_cuti_and_lembur(self):
        response = self.client.get(
            '/api/admin/state/export/',
            {'password': STATE_MANAGER_PASSWORD},
        )
        self.assertEqual(response.status_code, 200)
        body = response.content.decode('utf-8')
        self.assertIn('#hrd-system-state,v1', body)
        self.assertIn('__table__,permohonan_cuti', body)
        self.assertIn('MENUNGGU_SUPERVISOR', body)
        self.assertIn('Liburan keluarga', body)
        self.assertIn('__table__,permohonan_lembur', body)
        self.assertIn('MENUNGGU_HRD', body)
        self.assertIn('Closing bulan', body)
        self.assertIn('__table__,dinas', body)
        self.assertIn('__table__,cuti', body)
        self.assertIn('__table__,langganan', body)
        self.assertIn('__table__,notifikasi_dismiss', body)
        self.assertIn('__table__,koreksi', body)
        self.assertIn('ABSENSI', body)
        self.assertIn('__table__,tunjangan_obat', body)
        self.assertNotIn('djangoadmin', body)

    def test_round_trip_restore(self):
        csv_text = export_state_csv()
        original_cuti_count = PermohonanCuti.objects.count()
        original_lembur_count = PermohonanLembur.objects.count()
        original_hash = self.admin.user.password

        Lokasi.objects.create(id='XX', nama='Should vanish')
        self.worker.nama = 'CHANGED'
        self.worker.save(update_fields=['nama'])
        PermohonanCuti.objects.filter(pk=self.pending_cuti.pk).delete()
        Koreksi.objects.update(nominal=1)
        TunjanganObat.objects.update(nominal=1)
        self.assertTrue(Lokasi.objects.filter(id='XX').exists())
        self.assertEqual(Karyawan.objects.get(pk='1000001').nama, 'CHANGED')

        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            result = import_state_csv(csv_text)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(len(callbacks), 1)

        self.assertFalse(Lokasi.objects.filter(id='XX').exists())
        worker = Karyawan.objects.get(pk='1000001')
        self.assertEqual(worker.nama, 'Budi Santoso')
        self.assertEqual(worker.cuti_tahunan, 12)
        self.assertEqual(PermohonanCuti.objects.count(), original_cuti_count)
        self.assertEqual(PermohonanLembur.objects.count(), original_lembur_count)
        self.assertTrue(
            PermohonanCuti.objects.filter(
                alasan='Liburan keluarga',
                status=StatusPermohonanCuti.MENUNGGU_SUPERVISOR,
            ).exists()
        )
        self.assertTrue(
            PermohonanLembur.objects.filter(
                alasan='Closing bulan',
                status=StatusPermohonanLembur.MENUNGGU_HRD,
            ).exists()
        )
        self.assertTrue(
            Dinas.objects.filter(
                karyawan_id='1000001', tanggal=date(2026, 3, 16)
            ).exists()
        )
        self.assertTrue(
            Cuti.objects.filter(tanggal=date(2026, 2, 10)).exists()
        )
        self.assertTrue(
            Langganan.objects.filter(
                subscriber_id='0000003', target_id='1000001'
            ).exists()
        )
        self.assertTrue(
            NotifikasiDismiss.objects.filter(
                subscriber_id='0000003', permohonan=self.approved_cuti
            ).exists()
        )
        admin = Karyawan.objects.get(pk='0000003')
        self.assertEqual(admin.user.password, original_hash)
        self.assertTrue(User.objects.filter(username='djangoadmin').exists())
        koreksi = Koreksi.objects.get(karyawan_id='1000001')
        self.assertEqual(koreksi.tipe, TipeKoreksi.ABSENSI)
        self.assertEqual(koreksi.nominal, -150_000)
        self.assertEqual(koreksi.tanggal, date(2026, 2, 1))
        self.assertEqual(koreksi.memo, 'Telat, dibatalkan\nbaris kedua')
        tunjangan = TunjanganObat.objects.get(karyawan_id='1000001')
        self.assertEqual(tunjangan.nominal, 250_000)
        self.assertEqual(tunjangan.bulan, date(2026, 2, 1))

    def test_snapshot_without_koreksi_section_imports_as_empty(self):
        self.assertTrue(Koreksi.objects.exists())
        csv_text = export_state_csv()
        legacy = _without_table(csv_text, 'koreksi')
        self.assertNotIn('__table__,koreksi', legacy)

        result = import_state_csv(legacy)
        self.assertTrue(result.ok, result.errors)
        self.assertFalse(Koreksi.objects.exists())
        self.assertTrue(TunjanganObat.objects.exists())

    def test_snapshot_without_koreksi_memo_column_imports_blank_memo(self):
        rows = list(csv.reader(StringIO(export_state_csv())))
        out = StringIO()
        writer = csv.writer(out, lineterminator='\n')
        table = None
        memo_index = None
        for row in rows:
            if row and row[0] == '__table__':
                table = row[1] if len(row) > 1 else None
                memo_index = None
                writer.writerow(row)
                continue
            if table == 'koreksi' and memo_index is None and 'memo' in row:
                memo_index = row.index('memo')
            if table == 'koreksi' and memo_index is not None:
                row = row[:memo_index] + row[memo_index + 1:]
            writer.writerow(row)
        legacy = out.getvalue()
        self.assertNotIn('dibatalkan', legacy)

        result = import_state_csv(legacy)
        self.assertTrue(result.ok, result.errors)
        koreksi = Koreksi.objects.get(karyawan_id='1000001')
        self.assertEqual(koreksi.nominal, -150_000)
        self.assertEqual(koreksi.memo, '')

    def test_snapshot_without_tunjangan_obat_section_imports_as_empty(self):
        self.assertTrue(TunjanganObat.objects.exists())
        csv_text = export_state_csv()
        legacy = _without_table(csv_text, 'tunjangan_obat')
        self.assertNotIn('__table__,tunjangan_obat', legacy)

        result = import_state_csv(legacy)
        self.assertTrue(result.ok, result.errors)
        self.assertFalse(TunjanganObat.objects.exists())
        self.assertTrue(Koreksi.objects.filter(karyawan_id='1000001').exists())

    def test_dinas_round_trips_and_legacy_tipe_becomes_dinas(self):
        csv_text = export_state_csv()
        self.assertIn(
            'id,karyawan_id,alasan,tanggal,status,supervisor_id,hrd_approver_id',
            csv_text,
        )
        self.assertNotIn('hrd_approver_id,tipe', csv_text)

        result = import_state_csv(csv_text)
        self.assertTrue(result.ok, result.errors)
        self.assertTrue(
            Dinas.objects.filter(
                karyawan_id='1000001', tanggal=date(2026, 3, 16)
            ).exists()
        )
        self.assertFalse(
            PermohonanLembur.objects.filter(tanggal=date(2026, 3, 16)).exists()
        )

        legacy = _legacy_lembur_with_tipe(
            csv_text,
            [
                ['9001', '1000001', '', '2026-03-20', 'APPROVED', '', '', 'DINAS'],
                ['9002', '1000001', '', '2026-03-21', 'MENUNGGU_HRD', '', '', 'DINAS'],
            ],
        )
        restored = import_state_csv(legacy)
        self.assertTrue(restored.ok, restored.errors)
        self.assertFalse(Dinas.objects.filter(tanggal=date(2026, 3, 16)).exists())
        self.assertTrue(
            Dinas.objects.filter(
                karyawan_id='1000001', tanggal=date(2026, 3, 20)
            ).exists()
        )
        self.assertFalse(Dinas.objects.filter(tanggal=date(2026, 3, 21)).exists())
        self.assertFalse(
            PermohonanLembur.objects.filter(tanggal=date(2026, 3, 21)).exists()
        )
        self.assertFalse(
            PermohonanLembur.objects.filter(tanggal=date(2026, 3, 20)).exists()
        )
        self.assertTrue(
            PermohonanLembur.objects.filter(alasan='Closing bulan').exists()
        )

    def test_snapshot_without_dinas_section_imports_as_empty(self):
        self.assertTrue(Dinas.objects.exists())
        legacy = _without_table(export_state_csv(), 'dinas')
        self.assertNotIn('__table__,dinas', legacy)

        result = import_state_csv(legacy)
        self.assertTrue(result.ok, result.errors)
        self.assertFalse(Dinas.objects.exists())
        self.assertTrue(
            PermohonanLembur.objects.filter(alasan='Closing bulan').exists()
        )

    def test_base_gaji_round_trips_and_legacy_snapshot_defaults_zero(self):
        self.worker.base_gaji = 4_500_000
        self.worker.save(update_fields=['base_gaji'])
        csv_text = export_state_csv()
        self.assertIn(
            'karyawan_id,nama,lokasi_kerja_id,jabatan,wilayah,level,user_id,must_change_password,cuti_tahunan,base_gaji,gaji_bulanan,target_gaji,bca_transfer,status_k_tk,akumulasi_lembur,absensi_dihitung,lembur_dibayar,rate_lembur',
            csv_text,
        )

        result = import_state_csv(csv_text)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(Karyawan.objects.get(pk='1000001').base_gaji, 4_500_000)

        legacy = import_state_csv(_without_column(csv_text, 'karyawan', 'base_gaji'))
        self.assertTrue(legacy.ok, legacy.errors)
        self.assertEqual(Karyawan.objects.get(pk='1000001').base_gaji, 0)

    def test_payroll_fields_round_trip_and_legacy_snapshot_defaults(self):
        self.worker.gaji_bulanan = 5_000_000
        self.worker.target_gaji = 8_000_000
        self.worker.bca_transfer = 250_000
        self.worker.status_k_tk = 'K1'
        self.worker.absensi_dihitung = False
        self.worker.lembur_dibayar = True
        self.worker.rate_lembur = 20_000
        self.worker.save(
            update_fields=[
                'gaji_bulanan',
                'target_gaji',
                'bca_transfer',
                'status_k_tk',
                'absensi_dihitung',
                'lembur_dibayar',
                'rate_lembur',
            ]
        )
        csv_text = export_state_csv()

        result = import_state_csv(csv_text)
        self.assertTrue(result.ok, result.errors)
        worker = Karyawan.objects.get(pk='1000001')
        self.assertEqual(worker.gaji_bulanan, 5_000_000)
        self.assertEqual(worker.target_gaji, 8_000_000)
        self.assertEqual(worker.bca_transfer, 250_000)
        self.assertEqual(worker.status_k_tk, 'K1')
        self.assertEqual(worker.akumulasi_lembur, 0)
        self.assertFalse(worker.absensi_dihitung)
        self.assertTrue(worker.lembur_dibayar)
        self.assertEqual(worker.rate_lembur, 20_000)

        legacy_family = csv_text.replace(
            'akumulasi_lembur,absensi_dihitung,lembur_dibayar,rate_lembur\n',
            'akumulasi_lembur,absensi_dihitung,lembur_dibayar,rate_lembur,jumlah_anak,nikah\n',
            1,
        )
        legacy_family_result = import_state_csv(legacy_family)
        self.assertTrue(legacy_family_result.ok, legacy_family_result.errors)
        self.assertEqual(Karyawan.objects.get(pk='1000001').status_k_tk, 'K1')

        legacy_text = csv_text
        for column in (
            'gaji_bulanan',
            'target_gaji',
            'bca_transfer',
            'status_k_tk',
            'akumulasi_lembur',
            'absensi_dihitung',
            'lembur_dibayar',
            'rate_lembur',
        ):
            legacy_text = _without_column(legacy_text, 'karyawan', column)
        legacy = import_state_csv(legacy_text)
        self.assertTrue(legacy.ok, legacy.errors)
        worker = Karyawan.objects.get(pk='1000001')
        self.assertEqual(worker.gaji_bulanan, 0)
        self.assertIsNone(worker.target_gaji)
        self.assertIsNone(worker.bca_transfer)
        self.assertEqual(worker.status_k_tk, '')
        self.assertEqual(worker.akumulasi_lembur, 0)
        self.assertTrue(worker.absensi_dihitung)
        self.assertFalse(worker.lembur_dibayar)
        self.assertEqual(worker.rate_lembur, 0)

    def test_lembur_rule_on_import(self):
        self.worker.akumulasi_lembur = 3
        self.worker.save(update_fields=['akumulasi_lembur'])
        csv_text = _without_column(export_state_csv(), 'karyawan', 'rate_lembur')

        # An older snapshot can hold a paid employee with banked hours:
        # those hours are dropped, as migration karyawan 0015 does.
        paid_banked = _with_karyawan_value(csv_text, 'lembur_dibayar', 'true')
        result = import_state_csv(paid_banked)
        self.assertTrue(result.ok, result.errors)
        worker = Karyawan.objects.get(pk='1000001')
        self.assertTrue(worker.lembur_dibayar)
        self.assertEqual(worker.akumulasi_lembur, 0)
        self.assertEqual(worker.rate_lembur, 0)

        unpaid_rated = _with_karyawan_value(
            export_state_csv(), 'rate_lembur', '20000'
        )
        unpaid_rated = _with_karyawan_value(unpaid_rated, 'lembur_dibayar', 'false')
        rejected = import_state_csv(unpaid_rated)
        self.assertFalse(rejected.ok)
        self.assertTrue(
            any('rate_lembur harus 0' in error.message for error in rejected.errors),
            rejected.errors,
        )

    def test_legacy_gaji_section_is_skipped(self):
        csv_text = export_state_csv()
        legacy = csv_text.replace(
            '__table__,koreksi',
            '__table__,gaji\n'
            'id,karyawan_id,periode\n'
            '1,1000001,2026-02-01\n'
            '__table__,koreksi',
            1,
        )
        self.assertIn('__table__,gaji', legacy)

        result = import_state_csv(legacy)
        self.assertTrue(result.ok, result.errors)
        self.assertFalse(Gaji.objects.exists())
        self.assertTrue(Koreksi.objects.filter(karyawan_id='1000001').exists())

    def test_invalid_csv_writes_nothing(self):
        Karyawan.objects.filter(pk='1000001').update(nama='CHANGED')
        csv_text = export_state_csv()
        chopped = csv_text.split('__table__,absensi')[0]
        self.assertIn('CHANGED', chopped)

        result = import_state_csv(chopped)
        self.assertFalse(result.ok)
        self.assertTrue(
            any('absensi' in e.message for e in result.errors),
            result.errors,
        )
        self.assertEqual(Karyawan.objects.get(pk='1000001').nama, 'CHANGED')
        self.assertTrue(Lokasi.objects.filter(id='99').exists())

    def test_import_rejects_wrong_password_and_does_not_write(self):
        csv_text = export_state_csv()
        Karyawan.objects.filter(pk='1000001').update(nama='CHANGED')
        upload = BytesIO(csv_text.encode('utf-8'))
        upload.name = 'state.csv'

        response = self.client.post(
            '/api/admin/state/import/',
            {'file': upload, 'password': 'wrong'},
            format='multipart',
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Karyawan.objects.get(pk='1000001').nama, 'CHANGED')

    def test_import_api_round_trip(self):
        csv_text = export_state_csv()
        Lokasi.objects.create(id='YY', nama='Temporary')
        upload = BytesIO(csv_text.encode('utf-8'))
        upload.name = 'state.csv'

        response = self.client.post(
            '/api/admin/state/import/',
            {'file': upload, 'password': STATE_MANAGER_PASSWORD},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertFalse(Lokasi.objects.filter(id='YY').exists())
        self.assertEqual(payload['counts']['karyawan'], 2)
        self.assertEqual(payload['counts']['permohonan_cuti'], 2)
        self.assertEqual(payload['counts']['permohonan_lembur'], 1)
        self.assertEqual(payload['counts']['dinas'], 1)
        self.assertEqual(payload['counts']['langganan'], 1)
        self.assertEqual(payload['counts']['notifikasi_dismiss'], 1)
        self.assertEqual(payload['counts']['koreksi'], 1)
        self.assertEqual(payload['counts']['tunjangan_obat'], 1)

    def test_reset_requires_password_and_does_not_write(self):
        response = self.client.post(
            '/api/admin/state/reset/',
            {'password': 'wrong'},
            format='json',
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Karyawan.objects.count(), 2)
        self.assertTrue(PermohonanCuti.objects.exists())
        self.assertTrue(User.objects.filter(username='djangoadmin').exists())

    def test_reset_clears_state_and_preserves_seed_admin_login(self):
        Gaji.objects.create(
            karyawan=self.worker, level=1, periode=date(2026, 2, 1)
        )
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            response = self.client.post(
                '/api/admin/state/reset/',
                {'password': STATE_MANAGER_PASSWORD},
                format='json',
            )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(callbacks), 1)
        admin = Karyawan.objects.get()
        self.assertEqual(admin.karyawan_id, '0000003')
        self.assertEqual(admin.nama, 'Kenzie Mihardja')
        self.assertIsNone(admin.lokasi_kerja_id)
        self.assertEqual(admin.user.password, self.admin_password_hash)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(User.objects.get().pk, admin.user_id)
        self.assertTrue(Token.objects.filter(key=self.token.key).exists())

        self.assertFalse(Lokasi.objects.exists())
        self.assertFalse(Shift.objects.exists())
        self.assertFalse(Liburan.objects.exists())
        self.assertFalse(Absensi.objects.exists())
        self.assertFalse(PermohonanCuti.objects.exists())
        self.assertFalse(Cuti.objects.exists())
        self.assertFalse(PermohonanLembur.objects.exists())
        self.assertFalse(Dinas.objects.exists())
        self.assertFalse(Gaji.objects.exists())
        self.assertFalse(Koreksi.objects.exists())
        self.assertFalse(TunjanganObat.objects.exists())
        self.assertFalse(Langganan.objects.exists())
        self.assertFalse(NotifikasiDismiss.objects.exists())

    def _clear(self, tables, password=STATE_MANAGER_PASSWORD):
        return self.client.post(
            '/api/admin/state/clear/',
            {'tables': tables, 'password': password},
            format='json',
            HTTP_X_STATE_MANAGER_PASSWORD=password,
        )

    def test_models_list_requires_password(self):
        response = self.client.get('/api/admin/state/models/')
        self.assertEqual(response.status_code, 403)

        response = self.client.get(
            '/api/admin/state/models/',
            HTTP_X_STATE_MANAGER_PASSWORD=STATE_MANAGER_PASSWORD,
        )
        self.assertEqual(response.status_code, 200, response.content)
        ids = [row['id'] for row in response.json()['models']]
        self.assertIn('absensi', ids)
        self.assertNotIn('gaji', ids)
        self.assertIn('koreksi', ids)
        self.assertIn('dinas', ids)
        self.assertIn('kehadiran', ids)
        self.assertIn('rekap_absensi', ids)
        self.assertTrue(all(row['label'] for row in response.json()['models']))

    def test_clear_requires_password_and_does_not_write(self):
        response = self._clear(['liburan'], password='wrong')
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Liburan.objects.exists())
        self.assertEqual(Karyawan.objects.count(), 2)

    def test_clear_rejects_unknown_or_empty_selection(self):
        unknown = self._clear(['bukan_model'])
        self.assertEqual(unknown.status_code, 400)
        self.assertIn('tidak dikenal', unknown.json()['detail'])
        self.assertTrue(Liburan.objects.exists())

        empty = self._clear([])
        self.assertEqual(empty.status_code, 400)
        self.assertTrue(Koreksi.objects.exists())

    def test_clear_selected_models_only(self):
        punch = Absensi.objects.get()
        Kehadiran.objects.create(
            karyawan=self.worker,
            tanggal=punch.tanggal,
            absensi=punch,
            status=StatusKehadiran.HADIR,
        )
        Kehadiran.objects.create(
            karyawan=self.admin,
            tanggal=date(2026, 3, 3),
            status=StatusKehadiran.ALPA,
        )
        RekapAbsensi.objects.create(
            month=date(2026, 3, 1),
            karyawan=self.worker,
            hari_hadir=1,
        )

        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            response = self._clear(['absensi', 'liburan'])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(response.json()['deleted']['absensi'], 1)
        self.assertEqual(response.json()['deleted']['liburan'], 1)
        self.assertNotIn('gaji', response.json()['deleted'])

        self.assertFalse(Absensi.objects.exists())
        self.assertFalse(Liburan.objects.exists())
        self.assertFalse(Kehadiran.objects.filter(absensi__isnull=False).exists())
        self.assertTrue(
            Kehadiran.objects.filter(
                karyawan=self.admin, status=StatusKehadiran.ALPA
            ).exists()
        )
        self.assertTrue(RekapAbsensi.objects.exists())
        self.assertEqual(Karyawan.objects.count(), 2)
        self.assertTrue(Shift.objects.exists())
        self.assertTrue(Koreksi.objects.exists())
        self.assertTrue(PermohonanCuti.objects.exists())
        self.assertTrue(Cuti.objects.exists())
        self.assertTrue(PermohonanLembur.objects.exists())
        self.assertTrue(Langganan.objects.exists())
        self.assertTrue(User.objects.filter(username='djangoadmin').exists())

    def test_clear_rekap_and_kehadiran_without_absensi(self):
        punch = Absensi.objects.get()
        Kehadiran.objects.create(
            karyawan=self.worker,
            tanggal=punch.tanggal,
            absensi=punch,
            status=StatusKehadiran.HADIR,
        )
        rekap = RekapAbsensi.objects.create(
            month=date(2026, 3, 1),
            karyawan=self.worker,
            hari_hadir=1,
        )
        rekap.catatan.create(tanggal=punch.tanggal, pesan='Telat')

        response = self._clear(['kehadiran', 'rekap_absensi'])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Kehadiran.objects.exists())
        self.assertFalse(RekapAbsensi.objects.exists())
        self.assertTrue(Absensi.objects.filter(pk=punch.pk).exists())
        self.assertTrue(Koreksi.objects.exists())

    def test_clear_karyawan_refuses_when_dependents_remain(self):
        response = self._clear(['karyawan'])
        self.assertEqual(response.status_code, 400, response.content)
        detail = response.json()['detail']
        self.assertIn('Koreksi', detail)
        self.assertIn('Tunjangan obat', detail)
        self.assertIn('Akun login', detail)
        self.assertIn('Permohonan cuti', detail)
        self.assertIn('Dinas', detail)
        self.assertEqual(Karyawan.objects.count(), 2)
        self.assertTrue(self.worker.user_id)

    def test_clear_karyawan_keeps_seed_admin_and_other_models(self):
        Gaji.objects.create(
            karyawan=self.worker, level=1, periode=date(2026, 2, 1)
        )
        response = self._clear(
            [
                'karyawan',
                'auth_user',
                'absensi',
                'koreksi',
                'tunjangan_obat',
                'langganan',
                'notifikasi_dismiss',
                'permohonan_cuti',
                'cuti',
                'permohonan_lembur',
                'dinas',
            ]
        )
        self.assertEqual(response.status_code, 200, response.content)

        admin = Karyawan.objects.get()
        self.assertEqual(admin.karyawan_id, '0000003')
        self.assertEqual(admin.lokasi_kerja_id, '99')
        self.assertEqual(admin.user.password, self.admin_password_hash)
        self.assertTrue(Token.objects.filter(key=self.token.key).exists())
        self.assertTrue(User.objects.filter(username='djangoadmin').exists())
        self.assertEqual(User.objects.exclude(pk=admin.user_id).count(), 1)

        self.assertTrue(Lokasi.objects.filter(id='99').exists())
        self.assertTrue(Shift.objects.exists())
        self.assertTrue(Liburan.objects.exists())
        self.assertFalse(Absensi.objects.exists())
        self.assertFalse(Gaji.objects.exists())
        self.assertFalse(Koreksi.objects.exists())
        self.assertFalse(TunjanganObat.objects.exists())
        self.assertFalse(PermohonanCuti.objects.exists())
        self.assertFalse(Cuti.objects.exists())
        self.assertFalse(PermohonanLembur.objects.exists())
        self.assertFalse(Dinas.objects.exists())
        self.assertFalse(Langganan.objects.exists())
        self.assertFalse(NotifikasiDismiss.objects.exists())

    def test_clear_lokasi_requires_shift_and_absensi(self):
        refused = self._clear(['lokasi'])
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn('Shift', refused.json()['detail'])
        self.assertIn('Absensi', refused.json()['detail'])
        self.assertTrue(Lokasi.objects.filter(id='99').exists())

        response = self._clear(['lokasi', 'shift', 'absensi'])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Lokasi.objects.exists())
        self.assertFalse(Shift.objects.exists())
        self.assertFalse(Absensi.objects.exists())
        self.assertEqual(Karyawan.objects.count(), 2)
        self.assertIsNone(Karyawan.objects.get(pk='1000001').lokasi_kerja_id)
        self.assertTrue(Koreksi.objects.exists())
        self.assertTrue(Liburan.objects.exists())

    def test_clear_permohonan_cuti_requires_days_and_dismissals(self):
        response = self._clear(['permohonan_cuti'])
        self.assertEqual(response.status_code, 400, response.content)
        detail = response.json()['detail']
        self.assertIn('Hari cuti', detail)
        self.assertIn('Notifikasi ditutup', detail)
        self.assertTrue(PermohonanCuti.objects.exists())
        self.assertTrue(Cuti.objects.exists())

    def test_clear_auth_user_unlinks_logins_except_admin(self):
        worker_user_id = self.worker.user_id
        response = self._clear(['auth_user'])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['deleted']['auth_user'], 1)
        self.assertFalse(User.objects.filter(pk=worker_user_id).exists())
        self.worker.refresh_from_db()
        self.assertIsNone(self.worker.user_id)
        self.assertEqual(self.worker.nama, 'Budi Santoso')
        admin = Karyawan.objects.get(pk='0000003')
        self.assertEqual(admin.user.password, self.admin_password_hash)
        self.assertTrue(Token.objects.filter(key=self.token.key).exists())
        self.assertTrue(User.objects.filter(username='djangoadmin').exists())
        self.assertTrue(Koreksi.objects.exists())
