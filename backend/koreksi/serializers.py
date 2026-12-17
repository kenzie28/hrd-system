from rest_framework import serializers

from karyawan.models import Karyawan

from .models import Koreksi


class KoreksiSerializer(serializers.ModelSerializer):
    karyawan_id = serializers.PrimaryKeyRelatedField(
        source='karyawan',
        queryset=Karyawan.objects.all(),
        error_messages={'does_not_exist': 'Karyawan tidak ditemukan.'},
    )
    karyawan_nama = serializers.CharField(source='karyawan.nama', read_only=True)
    tipe_display = serializers.CharField(source='get_tipe_display', read_only=True)

    class Meta:
        model = Koreksi
        fields = [
            'id',
            'karyawan_id',
            'karyawan_nama',
            'tipe',
            'tipe_display',
            'nominal',
            'tanggal',
            'memo',
        ]
        extra_kwargs = {
            'tipe': {
                'error_messages': {
                    'invalid_choice': (
                        'Tipe harus Koreksi Admin atau Koreksi Absensi.'
                    ),
                },
            },
        }

    def validate_tanggal(self, value):
        # Payroll sums corrections on the first of the month, matching CSV import.
        return value.replace(day=1)
