"""Export and restore the full HRD database state as a sectioned CSV."""

from __future__ import annotations

import csv
import io
import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.db.models.signals import post_save
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.authtoken.models import Token

from absensi.invalidation import (
    expand_employee_months,
    expand_holiday_days,
    expand_location_changes,
    expand_shift_shapes,
    enqueue_days,
    suppress_signal_invalidation,
    tracked_months,
)
from absensi.models import Absensi, Kehadiran, RekapAbsensi, absensi_minute_key
from cuti.models import Cuti, PermohonanCuti, StatusPermohonanCuti, TipeCuti
from dinas.models import Dinas
from gaji.models import Gaji
from kalender_bersama.models import Langganan, NotifikasiDismiss
from koreksi.models import Koreksi, TipeKoreksi
from obat.models import TunjanganObat
from karyawan.models import Karyawan, StatusKTk
from karyawan.signals import ensure_portal_login
from lembur.models import PermohonanLembur, StatusPermohonanLembur
from liburan.models import Liburan
from lokasi.models import Lokasi
from shift.models import HariKerja, Shift

from .constants import (
    CLEAR_ORDER,
    CLEARABLE_LABELS,
    CLEARABLE_MODELS,
    LEGACY_EXTRA_COLUMNS,
    LEGACY_SKIPPED_TABLES,
    OPTIONAL_TABLE_COLUMNS,
    OPTIONAL_TABLES,
    STATE_FORMAT_MARKER,
    STATE_FORMAT_VERSION,
    STATE_MANAGER_PASSWORD,
    TABLE_ABSENSI,
    TABLE_AUTH_USER,
    TABLE_COLUMNS,
    TABLE_CUTI,
    TABLE_DINAS,
    TABLE_KEHADIRAN,
    TABLE_KARYAWAN,
    TABLE_KOREKSI,
    TABLE_LANGGANAN,
    TABLE_LIBURAN,
    TABLE_LOKASI,
    TABLE_NOTIFIKASI_DISMISS,
    TABLE_ORDER,
    TABLE_PERMOHONAN_CUTI,
    TABLE_PERMOHONAN_LEMBUR,
    TABLE_REKAP_ABSENSI,
    TABLE_SHIFT,
    TABLE_TUNJANGAN_OBAT,
)

RESET_ADMIN_KARYAWAN_ID = '0000003'


@dataclass
class StateError:
    row: int
    message: str


@dataclass
class StateImportResult:
    errors: list[StateError] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def serialize_import_result(result: StateImportResult) -> dict:
    return {
        'ok': result.ok,
        'counts': result.counts,
        'errors': [{'row': e.row, 'message': e.message} for e in result.errors],
    }


def password_matches(provided: str | None) -> bool:
    candidate = (provided or '').encode('utf-8')
    expected = STATE_MANAGER_PASSWORD.encode('utf-8')
    if len(candidate) != len(expected):
        # compare_digest requires equal length; still do a dummy compare
        secrets.compare_digest(expected, expected)
        return False
    return secrets.compare_digest(candidate, expected)


def extract_password(request) -> str:
    header = request.META.get('HTTP_X_STATE_MANAGER_PASSWORD', '') or ''
    if header:
        return str(header)
    if request.method == 'GET':
        return str(request.query_params.get('password') or '')
    data = getattr(request, 'data', None)
    if data is not None:
        return str(data.get('password') or '')
    return ''


@contextmanager
def without_karyawan_login_signal():
    post_save.disconnect(ensure_portal_login, sender=Karyawan)
    try:
        yield
    finally:
        post_save.connect(ensure_portal_login, sender=Karyawan)


def _cell(value) -> str:
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, timedelta):
        return _format_duration(value)
    if isinstance(value, datetime):
        dt = value
        if timezone.is_aware(dt):
            dt = timezone.localtime(dt)
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, time):
        return value.strftime('%H:%M:%S')
    if isinstance(value, Decimal):
        return format(value, 'f')
    return str(value)


def _format_duration(td: timedelta) -> str:
    total = int(td.total_seconds())
    sign = '-' if total < 0 else ''
    total = abs(total)
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    return f'{sign}{hours:02d}:{minutes:02d}:{seconds:02d}'


def _write_table(writer: csv.writer, name: str, columns: tuple[str, ...], rows: list[list[str]]):
    writer.writerow(['__table__', name])
    writer.writerow(columns)
    for row in rows:
        writer.writerow(row)


def export_state_csv() -> str:
    """Serialize every HRD state table into a sectioned CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator='\n')
    writer.writerow([STATE_FORMAT_MARKER, STATE_FORMAT_VERSION])

    lokasi_rows = [
        [_cell(obj.id), _cell(obj.nama)]
        for obj in Lokasi.objects.order_by('id')
    ]
    _write_table(writer, TABLE_LOKASI, TABLE_COLUMNS[TABLE_LOKASI], lokasi_rows)

    user_ids = list(
        Karyawan.objects.exclude(user_id=None).values_list('user_id', flat=True)
    )
    user_rows = []
    for obj in User.objects.filter(pk__in=user_ids).order_by('id'):
        user_rows.append(
            [
                _cell(obj.id),
                _cell(obj.username),
                _cell(obj.password),
                _cell(obj.email),
                _cell(obj.is_active),
                _cell(obj.is_staff),
                _cell(obj.is_superuser),
                _cell(obj.date_joined),
                _cell(obj.last_login),
            ]
        )
    _write_table(writer, TABLE_AUTH_USER, TABLE_COLUMNS[TABLE_AUTH_USER], user_rows)

    karyawan_rows = []
    for obj in Karyawan.objects.order_by('karyawan_id'):
        karyawan_rows.append(
            [
                _cell(obj.karyawan_id),
                _cell(obj.nama),
                _cell(obj.lokasi_kerja_id),
                _cell(obj.jabatan),
                _cell(obj.wilayah),
                _cell(obj.level),
                _cell(obj.user_id),
                _cell(obj.must_change_password),
                _cell(obj.cuti_tahunan),
                _cell(obj.base_gaji),
                _cell(obj.gaji_bulanan),
                _cell(obj.target_gaji),
                _cell(obj.bca_transfer),
                _cell(obj.status_k_tk),
                _cell(obj.akumulasi_lembur),
                _cell(obj.absensi_dihitung),
                _cell(obj.lembur_dibayar),
                _cell(obj.rate_lembur),
            ]
        )
    _write_table(writer, TABLE_KARYAWAN, TABLE_COLUMNS[TABLE_KARYAWAN], karyawan_rows)

    langganan_rows = []
    for obj in Langganan.objects.order_by('id'):
        langganan_rows.append(
            [
                _cell(obj.id),
                _cell(obj.subscriber_id),
                _cell(obj.target_id),
                _cell(obj.created_at),
            ]
        )
    _write_table(
        writer, TABLE_LANGGANAN, TABLE_COLUMNS[TABLE_LANGGANAN], langganan_rows
    )

    shift_rows = []
    for obj in Shift.objects.order_by('id'):
        shift_rows.append(
            [
                _cell(obj.id),
                _cell(obj.lokasi_kerja_id),
                _cell(obj.hari),
                _cell(obj.jam_masuk),
                _cell(obj.jam_keluar),
            ]
        )
    _write_table(writer, TABLE_SHIFT, TABLE_COLUMNS[TABLE_SHIFT], shift_rows)

    liburan_rows = [
        [_cell(obj.id), _cell(obj.nama), _cell(obj.tanggal)]
        for obj in Liburan.objects.order_by('id')
    ]
    _write_table(writer, TABLE_LIBURAN, TABLE_COLUMNS[TABLE_LIBURAN], liburan_rows)

    absensi_rows = []
    for obj in Absensi.objects.order_by('id'):
        absensi_rows.append(
            [
                _cell(obj.id),
                _cell(obj.karyawan_id),
                _cell(obj.lokasi_id),
                _cell(obj.tanggal),
                _cell(obj.jam_masuk),
                _cell(obj.durasi),
            ]
        )
    _write_table(writer, TABLE_ABSENSI, TABLE_COLUMNS[TABLE_ABSENSI], absensi_rows)

    permohonan_cuti_rows = []
    for obj in PermohonanCuti.objects.order_by('id'):
        permohonan_cuti_rows.append(
            [
                _cell(obj.id),
                _cell(obj.karyawan_id),
                _cell(obj.tipe),
                _cell(obj.alasan),
                _cell(obj.tanggal_mulai),
                _cell(obj.tanggal_selesai),
                _cell(obj.status),
                _cell(obj.supervisor_id),
                _cell(obj.hrd_approver_id),
            ]
        )
    _write_table(
        writer,
        TABLE_PERMOHONAN_CUTI,
        TABLE_COLUMNS[TABLE_PERMOHONAN_CUTI],
        permohonan_cuti_rows,
    )

    notifikasi_dismiss_rows = []
    for obj in NotifikasiDismiss.objects.order_by('id'):
        notifikasi_dismiss_rows.append(
            [
                _cell(obj.id),
                _cell(obj.subscriber_id),
                _cell(obj.permohonan_id),
                _cell(obj.dismissed_at),
            ]
        )
    _write_table(
        writer,
        TABLE_NOTIFIKASI_DISMISS,
        TABLE_COLUMNS[TABLE_NOTIFIKASI_DISMISS],
        notifikasi_dismiss_rows,
    )

    cuti_rows = [
        [_cell(obj.id), _cell(obj.permohonan_id), _cell(obj.tanggal)]
        for obj in Cuti.objects.order_by('id')
    ]
    _write_table(writer, TABLE_CUTI, TABLE_COLUMNS[TABLE_CUTI], cuti_rows)

    permohonan_lembur_rows = []
    for obj in PermohonanLembur.objects.order_by('id'):
        permohonan_lembur_rows.append(
            [
                _cell(obj.id),
                _cell(obj.karyawan_id),
                _cell(obj.alasan),
                _cell(obj.tanggal),
                _cell(obj.status),
                _cell(obj.supervisor_id),
                _cell(obj.hrd_approver_id),
            ]
        )
    _write_table(
        writer,
        TABLE_PERMOHONAN_LEMBUR,
        TABLE_COLUMNS[TABLE_PERMOHONAN_LEMBUR],
        permohonan_lembur_rows,
    )

    dinas_rows = [
        [_cell(obj.id), _cell(obj.karyawan_id), _cell(obj.tanggal)]
        for obj in Dinas.objects.order_by('id')
    ]
    _write_table(writer, TABLE_DINAS, TABLE_COLUMNS[TABLE_DINAS], dinas_rows)

    koreksi_rows = [
        [
            _cell(obj.id),
            _cell(obj.karyawan_id),
            _cell(obj.tipe),
            _cell(obj.nominal),
            _cell(obj.tanggal),
            _cell(obj.memo),
        ]
        for obj in Koreksi.objects.order_by('id')
    ]
    _write_table(writer, TABLE_KOREKSI, TABLE_COLUMNS[TABLE_KOREKSI], koreksi_rows)

    tunjangan_obat_rows = [
        [
            _cell(obj.id),
            _cell(obj.karyawan_id),
            _cell(obj.nominal),
            _cell(obj.bulan),
        ]
        for obj in TunjanganObat.objects.order_by('id')
    ]
    _write_table(
        writer,
        TABLE_TUNJANGAN_OBAT,
        TABLE_COLUMNS[TABLE_TUNJANGAN_OBAT],
        tunjangan_obat_rows,
    )

    return buf.getvalue()


def _blank_row(row: list[str]) -> bool:
    return all(not (cell or '').strip() for cell in row)


def parse_state_csv(text: str) -> tuple[dict[str, list[dict]], list[StateError]]:
    """Split a state CSV into table-name → row dicts (string values + _line)."""
    errors: list[StateError] = []
    tables: dict[str, list[dict]] = {}
    seen_headers: dict[str, list[str]] = {}

    reader = csv.reader(io.StringIO(text))
    seen_version = False
    current_table: str | None = None
    current_headers: list[str] | None = None
    expecting_headers = False
    skipping_legacy = False

    for line_no, raw_row in enumerate(reader, start=1):
        if _blank_row(raw_row):
            continue
        row = [(cell or '').strip() for cell in raw_row]

        if not seen_version:
            marker = row[0] if row else ''
            version = row[1] if len(row) > 1 else ''
            if marker != STATE_FORMAT_MARKER or version != STATE_FORMAT_VERSION:
                errors.append(
                    StateError(
                        line_no,
                        'File bukan snapshot hrd-system-state v1.',
                    )
                )
                return tables, errors
            seen_version = True
            continue

        if row and row[0] == '__table__':
            skipping_legacy = False
            if expecting_headers:
                errors.append(
                    StateError(
                        line_no,
                        f'Tabel "{current_table}" tidak memiliki baris header.',
                    )
                )
            name = row[1] if len(row) > 1 else ''
            if not name:
                errors.append(StateError(line_no, 'Nama tabel kosong pada penanda __table__.'))
                current_table = None
                current_headers = None
                expecting_headers = False
                continue
            if name in LEGACY_SKIPPED_TABLES:
                current_table = None
                current_headers = None
                expecting_headers = False
                skipping_legacy = True
                continue
            if name not in TABLE_COLUMNS:
                errors.append(StateError(line_no, f'Tabel tidak dikenal: "{name}".'))
                current_table = None
                current_headers = None
                expecting_headers = False
                continue
            if name in tables:
                errors.append(StateError(line_no, f'Tabel "{name}" muncul lebih dari sekali.'))
                current_table = None
                current_headers = None
                expecting_headers = False
                continue
            tables[name] = []
            current_table = name
            current_headers = None
            expecting_headers = True
            continue

        if skipping_legacy:
            continue

        if expecting_headers:
            expected = TABLE_COLUMNS[current_table]
            received = tuple(row)
            seen_headers[current_table] = list(received)
            optional = OPTIONAL_TABLE_COLUMNS.get(current_table, frozenset())
            ignored = LEGACY_EXTRA_COLUMNS.get(current_table, frozenset())
            missing = [c for c in expected if c not in received and c not in optional]
            extra = [c for c in received if c not in expected and c not in ignored]
            if missing or extra:
                parts = []
                if missing:
                    parts.append('kolom wajib hilang: ' + ', '.join(missing))
                if extra:
                    parts.append('kolom tidak dikenal: ' + ', '.join(extra))
                errors.append(
                    StateError(
                        line_no,
                        f'Tabel "{current_table}": {"; ".join(parts)}.',
                    )
                )
            current_headers = list(received)
            expecting_headers = False
            continue

        if current_table is None or current_headers is None:
            errors.append(StateError(line_no, 'Baris data muncul sebelum penanda __table__.'))
            continue

        padded = row + [''] * (len(current_headers) - len(row))
        record = {
            header: padded[i] if i < len(padded) else ''
            for i, header in enumerate(current_headers)
        }
        record['_line'] = str(line_no)
        tables[current_table].append(record)

    if not seen_version:
        errors.append(StateError(0, 'File bukan snapshot hrd-system-state v1.'))

    if expecting_headers:
        errors.append(
            StateError(0, f'Tabel "{current_table}" tidak memiliki baris header.')
        )

    for name in TABLE_ORDER:
        if name not in tables and name not in OPTIONAL_TABLES:
            errors.append(StateError(0, f'Tabel "{name}" tidak ada di file.'))

    return tables, errors


def _line_of(row: dict) -> int:
    try:
        return int(row.get('_line') or 0)
    except (TypeError, ValueError):
        return 0


def _req(row: dict, field: str, errors: list[StateError], table: str) -> str | None:
    value = (row.get(field) or '').strip()
    if not value:
        errors.append(
            StateError(_line_of(row), f'{table}.{field} wajib diisi.')
        )
        return None
    return value


def _opt(row: dict, field: str) -> str:
    return (row.get(field) or '').strip()


def _parse_bool(raw: str, line: int, field: str, errors: list[StateError]) -> bool | None:
    value = raw.strip().lower()
    if value in ('true', '1', 'yes'):
        return True
    if value in ('false', '0', 'no'):
        return False
    errors.append(StateError(line, f'{field} harus true atau false.'))
    return None


def _parse_int(raw: str, line: int, field: str, errors: list[StateError]) -> int | None:
    value = raw.strip()
    if not value:
        errors.append(StateError(line, f'{field} wajib diisi.'))
        return None
    try:
        return int(value)
    except ValueError:
        errors.append(StateError(line, f'{field} harus berupa bilangan bulat.'))
        return None


def _parse_opt_int(raw: str, line: int, field: str, errors: list[StateError]) -> int | None:
    value = raw.strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        errors.append(StateError(line, f'{field} harus berupa bilangan bulat.'))
        return None


def _parse_date(raw: str, line: int, field: str, errors: list[StateError]) -> date | None:
    value = raw.strip()
    if not value:
        errors.append(StateError(line, f'{field} wajib diisi.'))
        return None
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        errors.append(StateError(line, f'{field} harus berformat YYYY-MM-DD.'))
        return None


def _parse_time(raw: str, line: int, field: str, errors: list[StateError]) -> time | None:
    value = raw.strip()
    if not value:
        errors.append(StateError(line, f'{field} wajib diisi.'))
        return None
    for fmt in ('%H:%M:%S', '%H:%M'):
        try:
            return datetime.strptime(value, fmt).time()
        except ValueError:
            continue
    errors.append(StateError(line, f'{field} harus berformat HH:MM atau HH:MM:SS.'))
    return None


def _parse_duration(raw: str, line: int, field: str, errors: list[StateError]) -> timedelta | None:
    value = raw.strip()
    if not value:
        errors.append(StateError(line, f'{field} wajib diisi.'))
        return None
    sign = 1
    if value.startswith('-'):
        sign = -1
        value = value[1:]
    parts = value.split(':')
    if len(parts) != 3:
        errors.append(StateError(line, f'{field} harus berformat HH:MM:SS.'))
        return None
    try:
        hours, minutes, seconds = (int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        errors.append(StateError(line, f'{field} harus berformat HH:MM:SS.'))
        return None
    if minutes < 0 or minutes > 59 or seconds < 0 or seconds > 59:
        errors.append(StateError(line, f'{field} menit/detik tidak valid.'))
        return None
    return sign * timedelta(hours=hours, minutes=minutes, seconds=seconds)


def _parse_datetime(raw: str, line: int, field: str, errors: list[StateError], *, required: bool):
    value = raw.strip()
    if not value:
        if required:
            errors.append(StateError(line, f'{field} wajib diisi.'))
        return None
    dt = parse_datetime(value.replace(' ', 'T', 1))
    if dt is None:
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
            try:
                dt = datetime.strptime(value, fmt)
                break
            except ValueError:
                continue
    if dt is None:
        errors.append(
            StateError(line, f'{field} harus berformat YYYY-MM-DD HH:MM:SS.')
        )
        return None
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_default_timezone())
    return dt


def _choice(raw: str, allowed: set[str], line: int, field: str, errors: list[StateError]) -> str | None:
    value = raw.strip()
    if value not in allowed:
        errors.append(
            StateError(line, f'{field} tidak valid: "{value}".')
        )
        return None
    return value


def _normalize_and_validate(tables: dict[str, list[dict]]) -> tuple[dict, list[StateError]]:
    errors: list[StateError] = []
    typed: dict[str, list[dict]] = {name: [] for name in TABLE_ORDER}

    lokasi_ids: set[str] = set()
    for row in tables.get(TABLE_LOKASI, []):
        line = _line_of(row)
        pk = _req(row, 'id', errors, TABLE_LOKASI)
        nama = _req(row, 'nama', errors, TABLE_LOKASI)
        if pk is None or nama is None:
            continue
        if len(pk) > 2:
            errors.append(StateError(line, 'lokasi.id maksimal 2 karakter.'))
            continue
        if pk in lokasi_ids:
            errors.append(StateError(line, f'lokasi.id duplikat: {pk}.'))
            continue
        lokasi_ids.add(pk)
        typed[TABLE_LOKASI].append({'id': pk, 'nama': nama, '_line': line})

    user_ids: set[int] = set()
    usernames: set[str] = set()
    for row in tables.get(TABLE_AUTH_USER, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'auth_user.id', errors)
        username = _req(row, 'username', errors, TABLE_AUTH_USER)
        password = _req(row, 'password', errors, TABLE_AUTH_USER)
        is_active = _parse_bool(_opt(row, 'is_active') or 'true', line, 'is_active', errors)
        is_staff = _parse_bool(_opt(row, 'is_staff') or 'false', line, 'is_staff', errors)
        is_superuser = _parse_bool(
            _opt(row, 'is_superuser') or 'false', line, 'is_superuser', errors
        )
        date_joined = _parse_datetime(
            _opt(row, 'date_joined'), line, 'date_joined', errors, required=True
        )
        last_login = _parse_datetime(
            _opt(row, 'last_login'), line, 'last_login', errors, required=False
        )
        if None in (pk, username, password, is_active, is_staff, is_superuser, date_joined):
            continue
        if pk in user_ids:
            errors.append(StateError(line, f'auth_user.id duplikat: {pk}.'))
            continue
        if username in usernames:
            errors.append(StateError(line, f'auth_user.username duplikat: {username}.'))
            continue
        user_ids.add(pk)
        usernames.add(username)
        typed[TABLE_AUTH_USER].append(
            {
                'id': pk,
                'username': username,
                'password': password,
                'email': _opt(row, 'email'),
                'is_active': is_active,
                'is_staff': is_staff,
                'is_superuser': is_superuser,
                'date_joined': date_joined,
                'last_login': last_login,
                '_line': line,
            }
        )

    karyawan_ids: set[str] = set()
    for row in tables.get(TABLE_KARYAWAN, []):
        line = _line_of(row)
        kid = _req(row, 'karyawan_id', errors, TABLE_KARYAWAN)
        nama = _req(row, 'nama', errors, TABLE_KARYAWAN)
        level = _parse_int(_opt(row, 'level'), line, 'level', errors)
        must_change = _parse_bool(
            _opt(row, 'must_change_password') or 'true',
            line,
            'must_change_password',
            errors,
        )
        cuti_tahunan = _parse_int(
            _opt(row, 'cuti_tahunan') or '12', line, 'cuti_tahunan', errors
        )
        base_gaji = _parse_int(
            _opt(row, 'base_gaji') or '0', line, 'base_gaji', errors
        )
        if base_gaji is not None and base_gaji < 0:
            errors.append(StateError(line, 'base_gaji harus non-negatif.'))
            base_gaji = None
        gaji_bulanan = _parse_int(
            _opt(row, 'gaji_bulanan') or '0', line, 'gaji_bulanan', errors
        )
        if gaji_bulanan is not None and gaji_bulanan < 0:
            errors.append(StateError(line, 'gaji_bulanan harus non-negatif.'))
            gaji_bulanan = None
        target_gaji = _parse_opt_int(
            _opt(row, 'target_gaji'), line, 'target_gaji', errors
        )
        if target_gaji is not None and target_gaji < 0:
            errors.append(StateError(line, 'target_gaji harus non-negatif.'))
            target_gaji = None
        bca_transfer = _parse_opt_int(
            _opt(row, 'bca_transfer'), line, 'bca_transfer', errors
        )
        if bca_transfer is not None and bca_transfer < 0:
            errors.append(StateError(line, 'bca_transfer harus non-negatif.'))
            bca_transfer = None
        status_k_tk = _opt(row, 'status_k_tk')
        if status_k_tk and status_k_tk not in StatusKTk.values:
            errors.append(StateError(line, f'status_k_tk tidak valid: {status_k_tk}.'))
            status_k_tk = None
        akumulasi_lembur = _parse_int(
            _opt(row, 'akumulasi_lembur') or '0', line, 'akumulasi_lembur', errors
        )
        if akumulasi_lembur is not None and akumulasi_lembur < 0:
            errors.append(StateError(line, 'akumulasi_lembur harus non-negatif.'))
            akumulasi_lembur = None
        absensi_dihitung = _parse_bool(
            _opt(row, 'absensi_dihitung') or 'true',
            line,
            'absensi_dihitung',
            errors,
        )
        lembur_dibayar = _parse_bool(
            _opt(row, 'lembur_dibayar') or 'false',
            line,
            'lembur_dibayar',
            errors,
        )
        rate_lembur = _parse_int(
            _opt(row, 'rate_lembur') or '0', line, 'rate_lembur', errors
        )
        if rate_lembur is not None and rate_lembur < 0:
            errors.append(StateError(line, 'rate_lembur harus non-negatif.'))
            rate_lembur = None
        lokasi_kerja_id = _opt(row, 'lokasi_kerja_id') or None
        user_id = _parse_opt_int(_opt(row, 'user_id'), line, 'user_id', errors)
        if None in (
            kid,
            nama,
            level,
            must_change,
            cuti_tahunan,
            base_gaji,
            gaji_bulanan,
            status_k_tk,
            akumulasi_lembur,
            absensi_dihitung,
            lembur_dibayar,
            rate_lembur,
        ):
            continue
        if not lembur_dibayar and rate_lembur:
            errors.append(
                StateError(line, 'rate_lembur harus 0 jika lembur_dibayar false.')
            )
            continue
        if lembur_dibayar:
            # Snapshots from before rate_lembur may bank hours for a paid
            # employee. Migration karyawan 0015 dropped those hours too.
            akumulasi_lembur = 0
        if kid in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id duplikat: {kid}.'))
            continue
        if lokasi_kerja_id and lokasi_kerja_id not in lokasi_ids:
            errors.append(
                StateError(line, f'lokasi_kerja_id tidak ada di tabel lokasi: {lokasi_kerja_id}.')
            )
            continue
        if user_id is not None and user_id not in user_ids:
            errors.append(
                StateError(line, f'user_id tidak ada di tabel auth_user: {user_id}.')
            )
            continue
        if not 0 <= level <= 9:
            errors.append(StateError(line, 'level harus 0–9.'))
            continue
        karyawan_ids.add(kid)
        typed[TABLE_KARYAWAN].append(
            {
                'karyawan_id': kid,
                'nama': nama,
                'lokasi_kerja_id': lokasi_kerja_id,
                'jabatan': _opt(row, 'jabatan'),
                'wilayah': _opt(row, 'wilayah'),
                'level': level,
                'user_id': user_id,
                'must_change_password': must_change,
                'cuti_tahunan': cuti_tahunan,
                'base_gaji': base_gaji,
                'gaji_bulanan': gaji_bulanan,
                'target_gaji': target_gaji,
                'bca_transfer': bca_transfer,
                'status_k_tk': status_k_tk,
                'akumulasi_lembur': akumulasi_lembur,
                'absensi_dihitung': absensi_dihitung,
                'lembur_dibayar': lembur_dibayar,
                'rate_lembur': rate_lembur,
                '_line': line,
            }
        )

    langganan_ids: set[int] = set()
    langganan_keys: set[tuple] = set()
    for row in tables.get(TABLE_LANGGANAN, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'langganan.id', errors)
        subscriber_id = _req(row, 'subscriber_id', errors, TABLE_LANGGANAN)
        target_id = _req(row, 'target_id', errors, TABLE_LANGGANAN)
        created_at = _parse_datetime(
            _opt(row, 'created_at'), line, 'created_at', errors, required=False
        )
        if None in (pk, subscriber_id, target_id):
            continue
        if pk in langganan_ids:
            errors.append(StateError(line, f'langganan.id duplikat: {pk}.'))
            continue
        if subscriber_id not in karyawan_ids:
            errors.append(StateError(line, f'subscriber_id tidak ada: {subscriber_id}.'))
            continue
        if target_id not in karyawan_ids:
            errors.append(StateError(line, f'target_id tidak ada: {target_id}.'))
            continue
        if subscriber_id == target_id:
            errors.append(StateError(line, 'langganan tidak boleh ke diri sendiri.'))
            continue
        key = (subscriber_id, target_id)
        if key in langganan_keys:
            errors.append(
                StateError(line, f'langganan duplikat: {subscriber_id} → {target_id}.')
            )
            continue
        langganan_ids.add(pk)
        langganan_keys.add(key)
        typed[TABLE_LANGGANAN].append(
            {
                'id': pk,
                'subscriber_id': subscriber_id,
                'target_id': target_id,
                'created_at': created_at,
                '_line': line,
            }
        )

    hari_values = {choice.value for choice in HariKerja}
    shift_ids: set[int] = set()
    for row in tables.get(TABLE_SHIFT, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'shift.id', errors)
        lokasi_kerja_id = _req(row, 'lokasi_kerja_id', errors, TABLE_SHIFT)
        hari = _choice(_opt(row, 'hari'), hari_values, line, 'hari', errors)
        jam_masuk = _parse_time(_opt(row, 'jam_masuk'), line, 'jam_masuk', errors)
        jam_keluar = _parse_time(_opt(row, 'jam_keluar'), line, 'jam_keluar', errors)
        if None in (pk, lokasi_kerja_id, hari, jam_masuk, jam_keluar):
            continue
        if pk in shift_ids:
            errors.append(StateError(line, f'shift.id duplikat: {pk}.'))
            continue
        if lokasi_kerja_id not in lokasi_ids:
            errors.append(
                StateError(line, f'lokasi_kerja_id tidak ada di tabel lokasi: {lokasi_kerja_id}.')
            )
            continue
        shift_ids.add(pk)
        typed[TABLE_SHIFT].append(
            {
                'id': pk,
                'lokasi_kerja_id': lokasi_kerja_id,
                'hari': hari,
                'jam_masuk': jam_masuk,
                'jam_keluar': jam_keluar,
                '_line': line,
            }
        )

    liburan_ids: set[int] = set()
    for row in tables.get(TABLE_LIBURAN, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'liburan.id', errors)
        nama = _req(row, 'nama', errors, TABLE_LIBURAN)
        tanggal = _parse_date(_opt(row, 'tanggal'), line, 'tanggal', errors)
        if None in (pk, nama, tanggal):
            continue
        if pk in liburan_ids:
            errors.append(StateError(line, f'liburan.id duplikat: {pk}.'))
            continue
        liburan_ids.add(pk)
        typed[TABLE_LIBURAN].append(
            {'id': pk, 'nama': nama, 'tanggal': tanggal, '_line': line}
        )

    absensi_ids: set[int] = set()
    absensi_keys: set[tuple] = set()
    for row in tables.get(TABLE_ABSENSI, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'absensi.id', errors)
        karyawan_id = _req(row, 'karyawan_id', errors, TABLE_ABSENSI)
        lokasi_id = _req(row, 'lokasi_id', errors, TABLE_ABSENSI)
        tanggal = _parse_date(_opt(row, 'tanggal'), line, 'tanggal', errors)
        jam_masuk = _parse_time(_opt(row, 'jam_masuk'), line, 'jam_masuk', errors)
        durasi = _parse_duration(_opt(row, 'durasi'), line, 'durasi', errors)
        if None in (pk, karyawan_id, lokasi_id, tanggal, jam_masuk, durasi):
            continue
        if pk in absensi_ids:
            errors.append(StateError(line, f'absensi.id duplikat: {pk}.'))
            continue
        if karyawan_id not in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id tidak ada: {karyawan_id}.'))
            continue
        if lokasi_id not in lokasi_ids:
            errors.append(StateError(line, f'lokasi_id tidak ada: {lokasi_id}.'))
            continue
        key = absensi_minute_key(karyawan_id, lokasi_id, tanggal, jam_masuk, durasi)
        if key in absensi_keys:
            continue
        absensi_ids.add(pk)
        absensi_keys.add(key)
        typed[TABLE_ABSENSI].append(
            {
                'id': pk,
                'karyawan_id': karyawan_id,
                'lokasi_id': lokasi_id,
                'tanggal': tanggal,
                'jam_masuk': jam_masuk,
                'durasi': durasi,
                '_line': line,
            }
        )

    tipe_cuti = {choice.value for choice in TipeCuti}
    status_cuti = {choice.value for choice in StatusPermohonanCuti}
    permohonan_cuti_ids: set[int] = set()
    for row in tables.get(TABLE_PERMOHONAN_CUTI, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'permohonan_cuti.id', errors)
        karyawan_id = _req(row, 'karyawan_id', errors, TABLE_PERMOHONAN_CUTI)
        tipe = _choice(_opt(row, 'tipe'), tipe_cuti, line, 'tipe', errors)
        tanggal_mulai = _parse_date(_opt(row, 'tanggal_mulai'), line, 'tanggal_mulai', errors)
        tanggal_selesai = _parse_date(
            _opt(row, 'tanggal_selesai'), line, 'tanggal_selesai', errors
        )
        status = _choice(_opt(row, 'status'), status_cuti, line, 'status', errors)
        supervisor_id = _opt(row, 'supervisor_id') or None
        hrd_approver_id = _opt(row, 'hrd_approver_id') or None
        if None in (pk, karyawan_id, tipe, tanggal_mulai, tanggal_selesai, status):
            continue
        if pk in permohonan_cuti_ids:
            errors.append(StateError(line, f'permohonan_cuti.id duplikat: {pk}.'))
            continue
        if karyawan_id not in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id tidak ada: {karyawan_id}.'))
            continue
        if supervisor_id and supervisor_id not in karyawan_ids:
            errors.append(StateError(line, f'supervisor_id tidak ada: {supervisor_id}.'))
            continue
        if hrd_approver_id and hrd_approver_id not in karyawan_ids:
            errors.append(StateError(line, f'hrd_approver_id tidak ada: {hrd_approver_id}.'))
            continue
        permohonan_cuti_ids.add(pk)
        typed[TABLE_PERMOHONAN_CUTI].append(
            {
                'id': pk,
                'karyawan_id': karyawan_id,
                'tipe': tipe,
                'alasan': row.get('alasan') or '',
                'tanggal_mulai': tanggal_mulai,
                'tanggal_selesai': tanggal_selesai,
                'status': status,
                'supervisor_id': supervisor_id,
                'hrd_approver_id': hrd_approver_id,
                '_line': line,
            }
        )

    notifikasi_dismiss_ids: set[int] = set()
    notifikasi_dismiss_keys: set[tuple] = set()
    for row in tables.get(TABLE_NOTIFIKASI_DISMISS, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'notifikasi_dismiss.id', errors)
        subscriber_id = _req(row, 'subscriber_id', errors, TABLE_NOTIFIKASI_DISMISS)
        permohonan_id = _parse_int(
            _opt(row, 'permohonan_id'), line, 'permohonan_id', errors
        )
        dismissed_at = _parse_datetime(
            _opt(row, 'dismissed_at'), line, 'dismissed_at', errors, required=False
        )
        if None in (pk, subscriber_id, permohonan_id):
            continue
        if pk in notifikasi_dismiss_ids:
            errors.append(StateError(line, f'notifikasi_dismiss.id duplikat: {pk}.'))
            continue
        if subscriber_id not in karyawan_ids:
            errors.append(StateError(line, f'subscriber_id tidak ada: {subscriber_id}.'))
            continue
        if permohonan_id not in permohonan_cuti_ids:
            errors.append(
                StateError(
                    line,
                    f'permohonan_id tidak ada di permohonan_cuti: {permohonan_id}.',
                )
            )
            continue
        key = (subscriber_id, permohonan_id)
        if key in notifikasi_dismiss_keys:
            errors.append(
                StateError(
                    line,
                    f'notifikasi_dismiss duplikat: {subscriber_id} / {permohonan_id}.',
                )
            )
            continue
        notifikasi_dismiss_ids.add(pk)
        notifikasi_dismiss_keys.add(key)
        typed[TABLE_NOTIFIKASI_DISMISS].append(
            {
                'id': pk,
                'subscriber_id': subscriber_id,
                'permohonan_id': permohonan_id,
                'dismissed_at': dismissed_at,
                '_line': line,
            }
        )

    cuti_ids: set[int] = set()
    for row in tables.get(TABLE_CUTI, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'cuti.id', errors)
        permohonan_id = _parse_int(_opt(row, 'permohonan_id'), line, 'permohonan_id', errors)
        tanggal = _parse_date(_opt(row, 'tanggal'), line, 'tanggal', errors)
        if None in (pk, permohonan_id, tanggal):
            continue
        if pk in cuti_ids:
            errors.append(StateError(line, f'cuti.id duplikat: {pk}.'))
            continue
        if permohonan_id not in permohonan_cuti_ids:
            errors.append(
                StateError(line, f'permohonan_id tidak ada di permohonan_cuti: {permohonan_id}.')
            )
            continue
        cuti_ids.add(pk)
        typed[TABLE_CUTI].append(
            {
                'id': pk,
                'permohonan_id': permohonan_id,
                'tanggal': tanggal,
                '_line': line,
            }
        )

    status_lembur = {choice.value for choice in StatusPermohonanLembur}
    lembur_ids: set[int] = set()
    approved_lembur_days: set[tuple[str, date]] = set()
    dinas_ids: set[int] = set()
    dinas_days: set[tuple[str, date]] = set()

    def _take_dinas_day(karyawan_id, tanggal, line, pk):
        key = (karyawan_id, tanggal)
        if key in dinas_days:
            errors.append(
                StateError(line, f'dinas duplikat: {karyawan_id} / {tanggal}.')
            )
            return
        if key in approved_lembur_days:
            errors.append(
                StateError(
                    line,
                    f'{karyawan_id} / {tanggal} tidak boleh sekaligus lembur approved dan dinas.',
                )
            )
            return
        dinas_days.add(key)
        typed[TABLE_DINAS].append(
            {
                'id': pk,
                'karyawan_id': karyawan_id,
                'tanggal': tanggal,
                '_line': line,
            }
        )

    for row in tables.get(TABLE_DINAS, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'dinas.id', errors)
        karyawan_id = _req(row, 'karyawan_id', errors, TABLE_DINAS)
        tanggal = _parse_date(_opt(row, 'tanggal'), line, 'tanggal', errors)
        if None in (pk, karyawan_id, tanggal):
            continue
        if pk in dinas_ids:
            errors.append(StateError(line, f'dinas.id duplikat: {pk}.'))
            continue
        if karyawan_id not in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id tidak ada: {karyawan_id}.'))
            continue
        dinas_ids.add(pk)
        _take_dinas_day(karyawan_id, tanggal, line, pk)

    for row in tables.get(TABLE_PERMOHONAN_LEMBUR, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'permohonan_lembur.id', errors)
        karyawan_id = _req(row, 'karyawan_id', errors, TABLE_PERMOHONAN_LEMBUR)
        tanggal = _parse_date(_opt(row, 'tanggal'), line, 'tanggal', errors)
        status = _choice(_opt(row, 'status'), status_lembur, line, 'status', errors)
        raw_tipe = _opt(row, 'tipe')
        supervisor_id = _opt(row, 'supervisor_id') or None
        hrd_approver_id = _opt(row, 'hrd_approver_id') or None
        if None in (pk, karyawan_id, tanggal, status):
            continue
        if karyawan_id not in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id tidak ada: {karyawan_id}.'))
            continue
        if supervisor_id and supervisor_id not in karyawan_ids:
            errors.append(StateError(line, f'supervisor_id tidak ada: {supervisor_id}.'))
            continue
        if hrd_approver_id and hrd_approver_id not in karyawan_ids:
            errors.append(StateError(line, f'hrd_approver_id tidak ada: {hrd_approver_id}.'))
            continue
        if raw_tipe == 'DINAS':
            if status == StatusPermohonanLembur.APPROVED:
                _take_dinas_day(karyawan_id, tanggal, line, None)
            continue
        if raw_tipe not in ('', 'BIASA'):
            errors.append(StateError(line, f'tipe tidak dikenal: "{raw_tipe}".'))
            continue
        if pk in lembur_ids:
            errors.append(StateError(line, f'permohonan_lembur.id duplikat: {pk}.'))
            continue
        day_key = (karyawan_id, tanggal)
        if status == StatusPermohonanLembur.APPROVED and day_key in dinas_days:
            errors.append(
                StateError(
                    line,
                    f'{karyawan_id} / {tanggal} tidak boleh sekaligus lembur approved dan dinas.',
                )
            )
            continue
        lembur_ids.add(pk)
        if status == StatusPermohonanLembur.APPROVED:
            approved_lembur_days.add(day_key)
        typed[TABLE_PERMOHONAN_LEMBUR].append(
            {
                'id': pk,
                'karyawan_id': karyawan_id,
                'alasan': row.get('alasan') or '',
                'tanggal': tanggal,
                'status': status,
                'supervisor_id': supervisor_id,
                'hrd_approver_id': hrd_approver_id,
                '_line': line,
            }
        )

    koreksi_ids: set[int] = set()
    for row in tables.get(TABLE_KOREKSI, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'koreksi.id', errors)
        karyawan_id = _req(row, 'karyawan_id', errors, TABLE_KOREKSI)
        tipe = _choice(
            _opt(row, 'tipe'),
            {TipeKoreksi.ADMIN, TipeKoreksi.ABSENSI},
            line,
            'koreksi.tipe',
            errors,
        )
        nominal = _parse_int(_opt(row, 'nominal'), line, 'koreksi.nominal', errors)
        tanggal = _parse_date(_opt(row, 'tanggal'), line, 'koreksi.tanggal', errors)
        if tanggal is not None and tanggal.day != 1:
            errors.append(StateError(line, 'koreksi.tanggal harus tanggal 1.'))
            tanggal = None
        if None in (pk, karyawan_id, tipe, nominal, tanggal):
            continue
        if pk in koreksi_ids:
            errors.append(StateError(line, f'koreksi.id duplikat: {pk}.'))
            continue
        if karyawan_id not in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id tidak ada: {karyawan_id}.'))
            continue
        koreksi_ids.add(pk)
        typed[TABLE_KOREKSI].append(
            {
                'id': pk,
                'karyawan_id': karyawan_id,
                'tipe': tipe,
                'nominal': nominal,
                'tanggal': tanggal,
                'memo': row.get('memo') or '',
                '_line': line,
            }
        )

    tunjangan_obat_ids: set[int] = set()
    for row in tables.get(TABLE_TUNJANGAN_OBAT, []):
        line = _line_of(row)
        pk = _parse_int(_opt(row, 'id'), line, 'tunjangan_obat.id', errors)
        karyawan_id = _req(row, 'karyawan_id', errors, TABLE_TUNJANGAN_OBAT)
        nominal = _parse_int(
            _opt(row, 'nominal'), line, 'tunjangan_obat.nominal', errors
        )
        if nominal is not None and nominal < 0:
            errors.append(
                StateError(line, 'tunjangan_obat.nominal harus non-negatif.')
            )
            nominal = None
        bulan = _parse_date(_opt(row, 'bulan'), line, 'tunjangan_obat.bulan', errors)
        if bulan is not None and bulan.day != 1:
            errors.append(StateError(line, 'tunjangan_obat.bulan harus tanggal 1.'))
            bulan = None
        if None in (pk, karyawan_id, nominal, bulan):
            continue
        if pk in tunjangan_obat_ids:
            errors.append(StateError(line, f'tunjangan_obat.id duplikat: {pk}.'))
            continue
        if karyawan_id not in karyawan_ids:
            errors.append(StateError(line, f'karyawan_id tidak ada: {karyawan_id}.'))
            continue
        tunjangan_obat_ids.add(pk)
        typed[TABLE_TUNJANGAN_OBAT].append(
            {
                'id': pk,
                'karyawan_id': karyawan_id,
                'nominal': nominal,
                'bulan': bulan,
                '_line': line,
            }
        )

    karyawan_user_ids = set(
        Karyawan.objects.exclude(user_id=None).values_list('user_id', flat=True)
    )
    unlinked_users = User.objects.exclude(pk__in=karyawan_user_ids)
    csv_user_ids = {row['id'] for row in typed[TABLE_AUTH_USER]}
    csv_usernames = {row['username'] for row in typed[TABLE_AUTH_USER]}
    for user in unlinked_users:
        if user.id in csv_user_ids:
            errors.append(
                StateError(
                    0,
                    f'auth_user.id {user.id} bentrok dengan akun Django yang dipertahankan ({user.username}).',
                )
            )
        elif user.username in csv_usernames:
            errors.append(
                StateError(
                    0,
                    f'auth_user.username "{user.username}" bentrok dengan akun Django yang dipertahankan.',
                )
            )

    return typed, errors


def _wipe_hrd_state() -> list[int]:
    """Delete HRD rows. Returns karyawan-linked user ids that should be removed."""
    linked_user_ids = list(
        Karyawan.objects.exclude(user_id=None).values_list('user_id', flat=True)
    )
    Gaji.objects.all().delete()
    Koreksi.objects.all().delete()
    TunjanganObat.objects.all().delete()
    Dinas.objects.all().delete()
    PermohonanLembur.objects.all().delete()
    NotifikasiDismiss.objects.all().delete()
    Langganan.objects.all().delete()
    Cuti.objects.all().delete()
    PermohonanCuti.objects.all().delete()
    Absensi.objects.all().delete()
    Shift.objects.all().delete()
    Liburan.objects.all().delete()
    Token.objects.filter(user_id__in=linked_user_ids).delete()
    Karyawan.objects.all().delete()
    if linked_user_ids:
        User.objects.filter(pk__in=linked_user_ids).delete()
    Lokasi.objects.all().delete()
    return linked_user_ids


def _state_invalidation_keys(selected: set[str] | None = None) -> set[tuple[str, date]]:
    """Capture source effects before state rows (and their context) disappear."""
    selected = selected or {
        TABLE_ABSENSI,
        TABLE_CUTI,
        TABLE_PERMOHONAN_CUTI,
        TABLE_PERMOHONAN_LEMBUR,
        TABLE_SHIFT,
        TABLE_LIBURAN,
        TABLE_KARYAWAN,
        TABLE_LOKASI,
    }
    keys: set[tuple[str, date]] = set()
    if TABLE_ABSENSI in selected:
        keys.update(Absensi.objects.values_list('karyawan_id', 'tanggal'))
    if TABLE_CUTI in selected or TABLE_PERMOHONAN_CUTI in selected:
        keys.update(
            Cuti.objects.values_list('permohonan__karyawan_id', 'tanggal')
        )
    if TABLE_PERMOHONAN_LEMBUR in selected:
        keys.update(
            PermohonanLembur.objects.values_list('karyawan_id', 'tanggal')
        )
    if TABLE_LIBURAN in selected:
        keys.update(
            expand_holiday_days(Liburan.objects.values_list('tanggal', flat=True))
        )
    if TABLE_SHIFT in selected:
        keys.update(
            expand_shift_shapes(
                Shift.objects.values_list('lokasi_kerja_id', 'hari')
            )
        )
    if TABLE_KARYAWAN in selected:
        keys.update(
            expand_location_changes(
                (
                    (employee_id, location_id, None)
                    for employee_id, location_id in Karyawan.objects.values_list(
                        'pk', 'lokasi_kerja_id'
                    )
                )
            )
        )
    if TABLE_LOKASI in selected:
        keys.update(
            expand_location_changes(
                (
                    (employee_id, location_id, None)
                    for employee_id, location_id in Karyawan.objects.exclude(
                        lokasi_kerja_id=None
                    ).values_list('pk', 'lokasi_kerja_id')
                )
            )
        )
    return keys


def reset_hrd_state() -> None:
    """Delete all HRD data except the designated seed admin and linked login."""
    with transaction.atomic():
        admin = (
            Karyawan.objects.select_for_update()
            .select_related('user')
            .filter(karyawan_id=RESET_ADMIN_KARYAWAN_ID)
            .first()
        )
        if admin is None or admin.user_id is None:
            raise ValueError(
                'Admin 0000003 tidak ditemukan atau tidak memiliki akun login.'
            )

        invalidation_keys = _state_invalidation_keys()
        invalidation_keys.update(
            expand_employee_months([admin.pk], tracked_months())
        )
        with suppress_signal_invalidation():
            Gaji.objects.all().delete()
            Koreksi.objects.all().delete()
            TunjanganObat.objects.all().delete()
            Dinas.objects.all().delete()
            PermohonanLembur.objects.all().delete()
            NotifikasiDismiss.objects.all().delete()
            Langganan.objects.all().delete()
            Cuti.objects.all().delete()
            PermohonanCuti.objects.all().delete()
            Absensi.objects.all().delete()
            Shift.objects.all().delete()
            Liburan.objects.all().delete()

            Karyawan.objects.exclude(pk=admin.pk).delete()
            admin.lokasi_kerja = None
            admin.save(update_fields=['lokasi_kerja'])
            Lokasi.objects.all().delete()

            Token.objects.exclude(user_id=admin.user_id).delete()
            User.objects.exclude(pk=admin.user_id).delete()
        enqueue_days(invalidation_keys)


def list_clearable_models() -> list[dict[str, str]]:
    """Models the State Manager can wipe without touching the others."""
    return [{'id': model_id, 'label': label} for model_id, label in CLEARABLE_MODELS]


def _non_admin_fk(field: str) -> Q:
    """Match rows whose karyawan FK ``field`` points at someone other than the seed admin.

    When the seed admin row is absent, every non-null FK matches.
    """
    populated = Q(**{f'{field}__isnull': False})
    if not Karyawan.objects.filter(pk=RESET_ADMIN_KARYAWAN_ID).exists():
        return populated
    return populated & ~Q(**{field: RESET_ADMIN_KARYAWAN_ID})


def _missing_clear_dependencies(selected: set[str]) -> list[str]:
    """State tables that must be cleared together with ``selected``.

    A table is required when deleting the selection would CASCADE-delete it or
    when a PROTECT relation would reject the delete. Kehadiran and rekap are
    not required: karyawan delete only cascades rows of the removed employees,
    and absensi delete only cascades kehadiran rows that point at those punches.
    """
    needed: set[str] = set()

    if TABLE_LOKASI in selected:
        if Shift.objects.exists():
            needed.add(TABLE_SHIFT)
        if Absensi.objects.exists():
            needed.add(TABLE_ABSENSI)

    permohonan_blocked = False
    if TABLE_KARYAWAN in selected:
        if Absensi.objects.filter(_non_admin_fk('karyawan_id')).exists():
            needed.add(TABLE_ABSENSI)
        if Koreksi.objects.filter(_non_admin_fk('karyawan_id')).exists():
            needed.add(TABLE_KOREKSI)
        if TunjanganObat.objects.filter(_non_admin_fk('karyawan_id')).exists():
            needed.add(TABLE_TUNJANGAN_OBAT)
        if Langganan.objects.filter(
            _non_admin_fk('subscriber_id') | _non_admin_fk('target_id')
        ).exists():
            needed.add(TABLE_LANGGANAN)
        if NotifikasiDismiss.objects.filter(_non_admin_fk('subscriber_id')).exists():
            needed.add(TABLE_NOTIFIKASI_DISMISS)
        permohonan_blocked = PermohonanCuti.objects.filter(
            _non_admin_fk('karyawan_id')
            | _non_admin_fk('supervisor_id')
            | _non_admin_fk('hrd_approver_id')
        ).exists()
        if permohonan_blocked:
            needed.add(TABLE_PERMOHONAN_CUTI)
        if PermohonanLembur.objects.filter(
            _non_admin_fk('karyawan_id')
            | _non_admin_fk('supervisor_id')
            | _non_admin_fk('hrd_approver_id')
        ).exists():
            needed.add(TABLE_PERMOHONAN_LEMBUR)
        if Dinas.objects.filter(_non_admin_fk('karyawan_id')).exists():
            needed.add(TABLE_DINAS)
        if User.objects.filter(karyawan__isnull=False).exclude(
            karyawan__karyawan_id=RESET_ADMIN_KARYAWAN_ID
        ).exists():
            needed.add(TABLE_AUTH_USER)

    if TABLE_PERMOHONAN_CUTI in selected or permohonan_blocked:
        if Cuti.objects.exists():
            needed.add(TABLE_CUTI)
        if NotifikasiDismiss.objects.exists():
            needed.add(TABLE_NOTIFIKASI_DISMISS)

    missing = [model_id for model_id, _label in CLEARABLE_MODELS if model_id in needed]
    return [model_id for model_id in missing if model_id not in selected]


def _auth_user_ids_to_delete() -> list[int]:
    """Portal logins except the seed admin. Unlinked Django users are kept."""
    return list(
        User.objects.filter(karyawan__isnull=False)
        .exclude(karyawan__karyawan_id=RESET_ADMIN_KARYAWAN_ID)
        .values_list('pk', flat=True)
    )


def _delete_table(name: str, auth_user_ids: list[int]) -> int:
    if name == TABLE_REKAP_ABSENSI:
        count = RekapAbsensi.objects.count()
        RekapAbsensi.objects.all().delete()
        return count
    if name == TABLE_KEHADIRAN:
        count = Kehadiran.objects.count()
        Kehadiran.objects.all().delete()
        return count
    if name == TABLE_KOREKSI:
        count = Koreksi.objects.count()
        Koreksi.objects.all().delete()
        return count
    if name == TABLE_TUNJANGAN_OBAT:
        count = TunjanganObat.objects.count()
        TunjanganObat.objects.all().delete()
        return count
    if name == TABLE_PERMOHONAN_LEMBUR:
        count = PermohonanLembur.objects.count()
        PermohonanLembur.objects.all().delete()
        return count
    if name == TABLE_DINAS:
        count = Dinas.objects.count()
        Dinas.objects.all().delete()
        return count
    if name == TABLE_NOTIFIKASI_DISMISS:
        count = NotifikasiDismiss.objects.count()
        NotifikasiDismiss.objects.all().delete()
        return count
    if name == TABLE_LANGGANAN:
        count = Langganan.objects.count()
        Langganan.objects.all().delete()
        return count
    if name == TABLE_CUTI:
        count = Cuti.objects.count()
        Cuti.objects.all().delete()
        return count
    if name == TABLE_PERMOHONAN_CUTI:
        count = PermohonanCuti.objects.count()
        PermohonanCuti.objects.all().delete()
        return count
    if name == TABLE_ABSENSI:
        count = Absensi.objects.count()
        Absensi.objects.all().delete()
        return count
    if name == TABLE_SHIFT:
        count = Shift.objects.count()
        Shift.objects.all().delete()
        return count
    if name == TABLE_LIBURAN:
        count = Liburan.objects.count()
        Liburan.objects.all().delete()
        return count
    if name == TABLE_KARYAWAN:
        qs = Karyawan.objects.exclude(pk=RESET_ADMIN_KARYAWAN_ID)
        Gaji.objects.filter(karyawan__in=qs).delete()
        count = qs.count()
        qs.delete()
        return count
    if name == TABLE_AUTH_USER:
        if not auth_user_ids:
            return 0
        Token.objects.filter(user_id__in=auth_user_ids).delete()
        deleted, _detail = User.objects.filter(pk__in=auth_user_ids).delete()
        return len(auth_user_ids) if deleted else 0
    if name == TABLE_LOKASI:
        count = Lokasi.objects.count()
        Lokasi.objects.all().delete()
        return count
    raise ValueError(f'Model tidak dikenal: {name}.')


def clear_state_tables(table_names) -> dict[str, int]:
    """Delete every row in the named models and leave every other model in place.

    The seed admin (0000003) and that admin's login are never deleted.
    Request fails, and nothing is written, when another selected model's rows
    would be cascade-deleted or would block the delete through PROTECT.
    """
    if isinstance(table_names, str) or not isinstance(table_names, (list, tuple)):
        raise ValueError('Daftar model tidak valid.')
    if not table_names:
        raise ValueError('Pilih minimal satu model.')
    if not all(isinstance(name, str) and name.strip() for name in table_names):
        raise ValueError('Daftar model tidak valid.')

    unknown = [name for name in table_names if name not in CLEARABLE_LABELS]
    if unknown:
        raise ValueError(f'Model tidak dikenal: {", ".join(unknown)}.')

    selected = set(table_names)
    try:
        with transaction.atomic():
            missing = _missing_clear_dependencies(selected)
            if missing:
                labels = ', '.join(CLEARABLE_LABELS[name] for name in missing)
                raise ValueError(
                    'Model berikut masih mereferensi data yang dipilih dan harus ikut dihapus: '
                    f'{labels}.'
                )
            auth_user_ids = (
                _auth_user_ids_to_delete() if TABLE_AUTH_USER in selected else []
            )
            invalidation_keys = _state_invalidation_keys(selected)
            deleted: dict[str, int] = {}
            with suppress_signal_invalidation():
                for name in CLEAR_ORDER:
                    if name not in selected:
                        continue
                    deleted[name] = _delete_table(name, auth_user_ids)
            enqueue_days(invalidation_keys)
    except ProtectedError as exc:
        raise ValueError(
            'Penghapusan tertahan oleh data yang masih mereferensi model terpilih.'
        ) from exc
    return deleted


def _insert_state(typed: dict[str, list[dict]]) -> None:
    for row in typed[TABLE_LOKASI]:
        Lokasi.objects.create(id=row['id'], nama=row['nama'])

    for row in typed[TABLE_AUTH_USER]:
        User.objects.create(
            id=row['id'],
            username=row['username'],
            password=row['password'],
            email=row['email'],
            is_active=row['is_active'],
            is_staff=row['is_staff'],
            is_superuser=row['is_superuser'],
            date_joined=row['date_joined'],
            last_login=row['last_login'],
        )

    for row in typed[TABLE_KARYAWAN]:
        Karyawan.objects.create(
            karyawan_id=row['karyawan_id'],
            nama=row['nama'],
            lokasi_kerja_id=row['lokasi_kerja_id'],
            jabatan=row['jabatan'],
            wilayah=row['wilayah'],
            level=row['level'],
            user_id=row['user_id'],
            must_change_password=row['must_change_password'],
            cuti_tahunan=row['cuti_tahunan'],
            base_gaji=row['base_gaji'],
            gaji_bulanan=row['gaji_bulanan'],
            target_gaji=row['target_gaji'],
            bca_transfer=row['bca_transfer'],
            status_k_tk=row['status_k_tk'],
            akumulasi_lembur=row['akumulasi_lembur'],
            absensi_dihitung=row['absensi_dihitung'],
            lembur_dibayar=row['lembur_dibayar'],
            rate_lembur=row['rate_lembur'],
        )

    for row in typed[TABLE_LANGGANAN]:
        obj = Langganan(
            id=row['id'],
            subscriber_id=row['subscriber_id'],
            target_id=row['target_id'],
        )
        obj.save()
        if row.get('created_at') is not None:
            obj.created_at = row['created_at']
            obj.save(update_fields=['created_at'])

    for row in typed[TABLE_SHIFT]:
        Shift.objects.create(
            id=row['id'],
            lokasi_kerja_id=row['lokasi_kerja_id'],
            hari=row['hari'],
            jam_masuk=row['jam_masuk'],
            jam_keluar=row['jam_keluar'],
        )

    for row in typed[TABLE_LIBURAN]:
        Liburan.objects.create(id=row['id'], nama=row['nama'], tanggal=row['tanggal'])

    for row in typed[TABLE_ABSENSI]:
        Absensi.objects.create(
            id=row['id'],
            karyawan_id=row['karyawan_id'],
            lokasi_id=row['lokasi_id'],
            tanggal=row['tanggal'],
            jam_masuk=row['jam_masuk'],
            durasi=row['durasi'],
        )

    for row in typed[TABLE_PERMOHONAN_CUTI]:
        PermohonanCuti.objects.create(
            id=row['id'],
            karyawan_id=row['karyawan_id'],
            tipe=row['tipe'],
            alasan=row['alasan'],
            tanggal_mulai=row['tanggal_mulai'],
            tanggal_selesai=row['tanggal_selesai'],
            status=row['status'],
            supervisor_id=row['supervisor_id'],
            hrd_approver_id=row['hrd_approver_id'],
        )

    for row in typed[TABLE_NOTIFIKASI_DISMISS]:
        obj = NotifikasiDismiss(
            id=row['id'],
            subscriber_id=row['subscriber_id'],
            permohonan_id=row['permohonan_id'],
        )
        obj.save()
        if row.get('dismissed_at') is not None:
            obj.dismissed_at = row['dismissed_at']
            obj.save(update_fields=['dismissed_at'])

    for row in typed[TABLE_CUTI]:
        Cuti.objects.create(
            id=row['id'],
            permohonan_id=row['permohonan_id'],
            tanggal=row['tanggal'],
        )

    for row in typed[TABLE_PERMOHONAN_LEMBUR]:
        PermohonanLembur.objects.create(
            id=row['id'],
            karyawan_id=row['karyawan_id'],
            alasan=row['alasan'],
            tanggal=row['tanggal'],
            status=row['status'],
            supervisor_id=row['supervisor_id'],
            hrd_approver_id=row['hrd_approver_id'],
        )

    for row in typed[TABLE_DINAS]:
        fields = {
            'karyawan_id': row['karyawan_id'],
            'tanggal': row['tanggal'],
        }
        if row['id'] is not None:
            fields['id'] = row['id']
        Dinas.objects.create(**fields)

    for row in typed[TABLE_KOREKSI]:
        Koreksi.objects.create(
            id=row['id'],
            karyawan_id=row['karyawan_id'],
            tipe=row['tipe'],
            nominal=row['nominal'],
            tanggal=row['tanggal'],
            memo=row['memo'],
        )

    for row in typed[TABLE_TUNJANGAN_OBAT]:
        TunjanganObat.objects.create(
            id=row['id'],
            karyawan_id=row['karyawan_id'],
            nominal=row['nominal'],
            bulan=row['bulan'],
        )


def import_state_csv(text: str) -> StateImportResult:
    """Validate the snapshot, then atomically replace live HRD data with it."""
    result = StateImportResult()
    tables, parse_errors = parse_state_csv(text)
    if parse_errors:
        result.errors = parse_errors
        return result

    typed, validate_errors = _normalize_and_validate(tables)
    if validate_errors:
        result.errors = validate_errors
        return result

    try:
        with without_karyawan_login_signal():
            with transaction.atomic():
                invalidation_keys = _state_invalidation_keys()
                with suppress_signal_invalidation():
                    _wipe_hrd_state()
                    _insert_state(typed)
                imported_months = {
                    row['month'] for row in typed.get(TABLE_REKAP_ABSENSI, [])
                }
                imported_months.update(
                    row['tanggal'].replace(day=1)
                    for table in (
                        TABLE_ABSENSI,
                        TABLE_CUTI,
                        TABLE_PERMOHONAN_LEMBUR,
                        TABLE_LIBURAN,
                    )
                    for row in typed.get(table, [])
                )
                invalidation_keys.update(
                    expand_employee_months(
                        Karyawan.objects.values_list('pk', flat=True),
                        imported_months,
                    )
                )
                invalidation_keys.update(_state_invalidation_keys())
                enqueue_days(invalidation_keys)
    except Exception as exc:  # noqa: BLE001 — surface any DB failure as import error
        result.errors.append(
            StateError(0, f'Gagal menyimpan state: {exc}')
        )
        return result

    result.counts = {name: len(typed.get(name, [])) for name in TABLE_ORDER}
    return result
