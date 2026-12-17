"""Build one employee's payroll snapshot for a month."""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Sum

from absensi.models import Kehadiran, StatusKehadiran
from cuti.models import Cuti, TipeCuti
from karyawan.models import Karyawan, _completed_years
from koreksi.models import Koreksi, TipeKoreksi
from dinas.models import Dinas
from obat.models import TunjanganObat

from .lembur_bayar import hitung_lembur
from .models import Gaji, ProsesGajiJob, StatusProsesGaji
from .ter import ter_fraction

TUNJANGAN_DINAS_PER_HARI = 110_000
_JP_AGE_CUTOFF = 60
_TELAT_POTONG_CUTI_MENIT = 60

_BPJS_OF_BASE = (
    ('pot_bpjs_jht', Decimal('0.02')),
    ('pot_bpjs_jp', Decimal('0.01')),
    ('pot_bpjs_kesehatan', Decimal('0.01')),
    ('beban_bpjs_kesehatan', Decimal('0.04')),
    ('beban_bpjs_jht', Decimal('0.037')),
    ('beban_bpjs_jp', Decimal('0.02')),
    ('beban_bpjs_jkm', Decimal('0.003')),
    ('beban_bjps_jkk', Decimal('0.0024')),
)


def round_half_up(amount: Decimal) -> int:
    return int(amount.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def parse_bulan(value) -> date:
    """Accept ``YYYY-MM`` and return the first day of that month."""
    if not isinstance(value, str):
        raise ValueError('bulan harus format YYYY-MM.')
    parts = value.split('-')
    if len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 2:
        raise ValueError('bulan harus format YYYY-MM.')
    try:
        year = int(parts[0])
        month = int(parts[1])
        return date(year, month, 1)
    except ValueError as exc:
        raise ValueError('bulan harus format YYYY-MM.') from exc


def next_month(periode: date) -> date:
    if periode.month == 12:
        return date(periode.year + 1, 1, 1)
    return date(periode.year, periode.month + 1, 1)


def latest_processed_periode() -> date | None:
    """The newest month whose Proses Gaji finished and whose rows still exist.

    A failed run does not count, so a half-written month never moves the window
    forward. Months wiped by a state reset do not count either.
    """
    return (
        ProsesGajiJob.objects.filter(
            status=StatusProsesGaji.SUCCEEDED,
            periode__in=Gaji.objects.values('periode'),
        )
        .order_by('-periode')
        .values_list('periode', flat=True)
        .first()
    )


def prosesable_months() -> list[date] | None:
    """The months Proses Gaji may run for: the latest processed month (to
    reprocess it) and the month after it. ``None`` when no month has been
    processed yet, so any month may be the first.
    """
    latest = latest_processed_periode()
    if latest is None:
        return None
    return [latest, next_month(latest)]


def proses_bulan_error(periode: date) -> str | None:
    """Why Proses Gaji may not run for this month, or ``None`` when it may."""
    allowed = prosesable_months()
    if allowed is None or date(periode.year, periode.month, 1) in allowed:
        return None
    latest, following = allowed
    return (
        f'Proses gaji hanya bisa untuk bulan {latest:%Y-%m} (proses ulang) '
        f'atau {following:%Y-%m}.'
    )


def month_bounds(periode: date) -> tuple[date, date]:
    start = date(periode.year, periode.month, 1)
    last = calendar.monthrange(start.year, start.month)[1]
    return start, date(start.year, start.month, last)


def _attendance(karyawan: Karyawan, start: date, end: date) -> dict:
    rows = Kehadiran.objects.filter(
        karyawan=karyawan, tanggal__gte=start, tanggal__lte=end
    )
    sums = rows.aggregate(total_menit_telat=Sum('menit_telat'))
    return {
        'hari_hadir': rows.filter(status=StatusKehadiran.HADIR).count(),
        'hari_telat': rows.filter(menit_telat__gt=0).count(),
        'total_menit_telat': sums['total_menit_telat'] or 0,
        'hari_alpa': rows.filter(status=StatusKehadiran.ALPA).count(),
    }


def _leave_days(karyawan: Karyawan, start: date, end: date) -> dict:
    sakit: set[date] = set()
    tahunan: set[date] = set()
    tambahan: set[date] = set()
    off: set[date] = set()
    rows = Cuti.objects.filter(
        permohonan__karyawan=karyawan,
        tanggal__gte=start,
        tanggal__lte=end,
    ).values_list('tanggal', 'permohonan__tipe')
    for tanggal, tipe in rows:
        if tipe == TipeCuti.SAKIT:
            sakit.add(tanggal)
        elif tipe == TipeCuti.TAHUNAN:
            tahunan.add(tanggal)
        elif tipe == TipeCuti.IZIN_OFF:
            off.add(tanggal)
        elif tipe.startswith('CUTI_'):
            tambahan.add(tanggal)
    return {
        'hari_sakit': len(sakit),
        'hari_cuti_tahunan': len(tahunan),
        'hari_cuti_tambahan': len(tambahan),
        'hari_off': len(off),
    }


def _hari_dinas(karyawan: Karyawan, start: date, end: date) -> int:
    return Dinas.objects.filter(
        karyawan=karyawan,
        tanggal__gte=start,
        tanggal__lte=end,
    ).count()


def _nominal_sum(queryset) -> int:
    return queryset.aggregate(total=Sum('nominal'))['total'] or 0


def _above_jp_age(karyawan: Karyawan, on: date) -> bool:
    """True once completed age from tanggal_lahir is over 60 on ``on``."""
    if karyawan.tanggal_lahir is None:
        return False
    return _completed_years(karyawan.tanggal_lahir, on) > _JP_AGE_CUTOFF


def build_gaji(karyawan: Karyawan, periode: date) -> Gaji:
    """Fill a new payroll row for this employee and month. The caller saves it."""
    start, end = month_bounds(periode)
    gaji = Gaji(karyawan=karyawan, periode=start)

    gaji.level = karyawan.level
    gaji.jabatan = karyawan.jabatan
    gaji.lembur_dibayar = karyawan.lembur_dibayar
    gaji.rate_lembur = karyawan.rate_lembur
    gaji.status_k_tk = karyawan.status_k_tk
    gaji.base_gaji_bpjs = int(karyawan.base_gaji)
    gaji.gaji_bulanan = int(karyawan.gaji_bulanan)
    if karyawan.target_gaji is None:
        gaji.gaji_tambahan = 0
    else:
        gaji.gaji_tambahan = max(
            0, int(karyawan.target_gaji) - int(karyawan.gaji_bulanan)
        )
    gaji.bca_transfer = (
        None if karyawan.bca_transfer is None else int(karyawan.bca_transfer)
    )

    for field, value in _attendance(karyawan, start, end).items():
        setattr(gaji, field, value)
    lembur = hitung_lembur(karyawan, start, end)
    gaji.jam_lembur = lembur.jam
    gaji.hari_lembur = lembur.hari
    for field, value in _leave_days(karyawan, start, end).items():
        setattr(gaji, field, value)
    gaji.hari_dinas = _hari_dinas(karyawan, start, end)

    gaji.tunjangan_obat = _nominal_sum(
        TunjanganObat.objects.filter(karyawan=karyawan, bulan=start)
    )
    gaji.koreksi_absensi = _nominal_sum(
        Koreksi.objects.filter(
            karyawan=karyawan, tanggal=start, tipe=TipeKoreksi.ABSENSI
        )
    )
    gaji.koreksi_admin = _nominal_sum(
        Koreksi.objects.filter(
            karyawan=karyawan, tanggal=start, tipe=TipeKoreksi.ADMIN
        )
    )

    if karyawan.absensi_dihitung:
        pot_alpa = Decimal(gaji.hari_alpa) * Decimal(gaji.gaji_bulanan) / Decimal(20)
    else:
        pot_alpa = Decimal(0)
    gaji_lembur = lembur.gaji
    tunjangan_dinas = Decimal(gaji.hari_dinas) * Decimal(TUNJANGAN_DINAS_PER_HARI)
    uang_terima_kasih = Decimal(0)

    has_bpjs = bool((karyawan.no_bpjs or '').strip())
    if has_bpjs:
        base = Decimal(gaji.base_gaji_bpjs)
        bpjs = {field: base * rate for field, rate in _BPJS_OF_BASE}
        if _above_jp_age(karyawan, end):
            bpjs['pot_bpjs_jp'] = Decimal(0)
            bpjs['beban_bpjs_jp'] = Decimal(0)
    else:
        bpjs = {field: Decimal(0) for field, _rate in _BPJS_OF_BASE}

    benefit = (
        bpjs['beban_bpjs_kesehatan']
        + bpjs['beban_bpjs_jkm']
        + bpjs['beban_bjps_jkk']
    )
    # Tax base stays exact. Tunjangan dinas, lembur, obat, koreksi, and the
    # other wage components are all inside this sum; none of them is rounded first.
    net = (
        Decimal(gaji.gaji_bulanan)
        + benefit
        + gaji_lembur
        + Decimal(gaji.tunjangan_obat)
        + tunjangan_dinas
        - pot_alpa
        + Decimal(gaji.koreksi_absensi)
        + Decimal(gaji.koreksi_admin)
        + uang_terima_kasih
    )
    if has_bpjs:
        fraction = ter_fraction(gaji.ter_status, net)
        pph = net * fraction
        gaji.persentase_pph21 = (fraction * Decimal(100)).quantize(Decimal('0.01'))
    else:
        pph = Decimal(0)
        gaji.persentase_pph21 = Decimal('0.00')
    # Employee BPJS is withheld from take-home. Like benefit and pph, it comes
    # off the exact amounts; the components are rounded only when stored.
    pot_bpjs = (
        bpjs['pot_bpjs_jht'] + bpjs['pot_bpjs_jp'] + bpjs['pot_bpjs_kesehatan']
    )
    total = net - benefit - pph - pot_bpjs

    gaji.pot_alpa = round_half_up(pot_alpa)
    gaji.gaji_lembur = round_half_up(gaji_lembur)
    gaji.tunjangan_dinas = round_half_up(tunjangan_dinas)
    gaji.uang_terima_kasih = round_half_up(uang_terima_kasih)
    for field, amount in bpjs.items():
        setattr(gaji, field, round_half_up(amount))
    gaji.pot_pph21 = round_half_up(pph)
    gaji.total_gaji = round_half_up(max(Decimal(0), total))
    return gaji


def _cuti_dikurangi_telat(total_menit_telat: int, sisa_cuti: int) -> int:
    """One annual-leave day once the month's late minutes reach 60."""
    if total_menit_telat >= _TELAT_POTONG_CUTI_MENIT and sisa_cuti > 0:
        return 1
    return 0


def write_gaji(karyawan: Karyawan, periode: date) -> Gaji:
    """Replace every payroll row for this employee and month with a new one.

    Unpaid overtime hours are added to ``akumulasi_lembur``. The previous
    row's ``jam_diakumulasi`` is removed first, so running this again for the
    same month replaces that month's hours.

    Sixty or more late minutes remove one day from ``cuti_tahunan``. The
    previous row's ``cuti_tahunan_dikurangi`` is restored first, so running
    this again replaces that deduction instead of stacking it.
    """
    start, end = month_bounds(periode)
    with transaction.atomic():
        locked = Karyawan.objects.select_for_update().get(pk=karyawan.pk)
        month_rows = Gaji.objects.filter(
            karyawan=locked,
            periode__gte=start,
            periode__lte=end,
        )
        previous = month_rows.aggregate(
            lembur=Sum('jam_diakumulasi'),
            cuti=Sum('cuti_tahunan_dikurangi'),
        )
        previous_lembur = previous['lembur'] or 0
        previous_cuti = previous['cuti'] or 0
        month_rows.delete()
        gaji = build_gaji(locked, periode)
        credited = 0 if locked.lembur_dibayar else gaji.jam_lembur
        gaji.jam_diakumulasi = credited
        sisa_cuti = locked.cuti_tahunan + previous_cuti
        dipotong = _cuti_dikurangi_telat(gaji.total_menit_telat, sisa_cuti)
        gaji.cuti_tahunan_dikurangi = dipotong
        gaji.save()
        locked.akumulasi_lembur = max(
            0, locked.akumulasi_lembur - previous_lembur + credited
        )
        locked.cuti_tahunan = sisa_cuti - dipotong
        locked.save(update_fields=['akumulasi_lembur', 'cuti_tahunan'])
    return gaji


def gaji_for_month(periode: date):
    start, _end = month_bounds(periode)
    return (
        Gaji.objects.filter(periode=start)
        .select_related('karyawan')
        .order_by('karyawan__nama', 'karyawan_id')
    )
