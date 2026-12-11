"""Server-to-server lookups for other company systems (e.g. the B2B system).

Protected by SYSTEM_API_KEY in the `X-System-Key` header. This key is kept on
the backend only: the frontend nginx containers inject API_KEY into every
browser request, so API_KEY alone cannot guard data meant for servers.
When SYSTEM_API_KEY is blank, these endpoints refuse every request.
"""

import hmac
import re

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Karyawan

SYSTEM_KEY_HEADER = 'HTTP_X_SYSTEM_KEY'
KARYAWAN_ID_RE = re.compile(r'\d{7}')
MAX_IDS = 500


def system_key_error(request):
    expected = settings.SYSTEM_API_KEY
    if not expected:
        return Response(
            {'detail': 'System API is disabled. Set SYSTEM_API_KEY on the HRD backend.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    provided = request.META.get(SYSTEM_KEY_HEADER, '')
    if not hmac.compare_digest(provided.encode(), expected.encode()):
        return Response({'detail': 'Invalid or missing system key.'}, status=status.HTTP_401_UNAUTHORIZED)
    return None


class SystemKaryawanView(APIView):
    """GET /api/system/karyawan/?ids=0000003,0000011 → names for those ids (unknown ids are left out).

    Without ids: every active karyawan. Only id, nama and aktif are returned.
    """

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        error = system_key_error(request)
        if error is not None:
            return error
        raw_ids = request.query_params.get('ids')
        today = timezone.localdate()
        if raw_ids is None:
            qs = Karyawan.objects.filter(Q(tanggal_keluar__isnull=True) | Q(tanggal_keluar__gte=today))
        else:
            ids = sorted({part.strip() for part in raw_ids.split(',') if part.strip()})
            if len(ids) > MAX_IDS:
                return Response({'detail': f'At most {MAX_IDS} ids per request.'}, status=status.HTTP_400_BAD_REQUEST)
            bad = [value for value in ids if not KARYAWAN_ID_RE.fullmatch(value)]
            if bad:
                return Response(
                    {'detail': 'Every id must be 7 digits.', 'invalid': bad[:20]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = Karyawan.objects.filter(karyawan_id__in=ids)
        rows = qs.order_by('karyawan_id').values_list('karyawan_id', 'nama', 'tanggal_keluar')
        return Response({
            'karyawan': [
                {
                    'karyawan_id': karyawan_id,
                    'nama': nama,
                    'aktif': tanggal_keluar is None or tanggal_keluar >= today,
                }
                for karyawan_id, nama, tanggal_keluar in rows
            ]
        })
