from django.contrib import admin

from .models import Karyawan


@admin.register(Karyawan)
class KaryawanAdmin(admin.ModelAdmin):
    list_display = [
        'karyawan_id',
        'nama',
        'lokasi_kerja',
        'jabatan',
        'wilayah',
        'level',
        'cuti_tahunan',
        'status_k_tk',
        'akumulasi_lembur',
        'user',
        'must_change_password',
    ]
    exclude = (
        'base_gaji',
        'gaji_bulanan',
        'target_gaji',
        'bca_transfer',
        'absensi_dihitung',
        'lembur_dibayar',
        'rate_lembur',
    )
    list_editable = ['cuti_tahunan']
    list_filter = ['level', 'lokasi_kerja', 'wilayah']
    search_fields = ['karyawan_id', 'nama']
