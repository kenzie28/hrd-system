from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from absensi.admin_views import AdminAbsensiImportView
from gaji.admin_views import (
    AdminGajiExportView,
    AdminGajiKaryawanDetailView,
    AdminGajiKaryawanListView,
    AdminGajiMonthView,
    AdminProsesGajiDetailView,
    AdminProsesGajiView,
)
from gaji.diagnostik_views import AdminGajiDiagnostikExportView
from absensi.views import AbsensiViewSet, PortalAbsensiViewSet, PortalKehadiranViewSet
from shift.admin_views import AdminShiftImportView
from shift.views import ShiftViewSet
from lokasi.views import LokasiViewSet
from lokasi.admin_views import AdminLokasiImportView, AdminLokasiViewSet
from cuti.admin_views import (
    AdminCutiSakitImportView,
    AdminCutiTahunanImportView,
    AdminCutiViewSet,
    AdminIzinOffImportView,
)
from cuti.views import CutiViewSet, PortalCutiViewSet
from kalender_bersama.views import (
    KalenderView,
    KaryawanSearchView,
    LanggananDestroyView,
    LanggananListCreateView,
    NotifikasiDismissView,
    NotifikasiListView,
)
from dinas.admin_views import AdminDinasImportView, AdminDinasViewSet
from lembur.admin_views import AdminLemburImportView, AdminLemburViewSet
from lembur.views import PortalLemburViewSet
from koreksi.admin_views import AdminKoreksiImportView, AdminKoreksiViewSet
from obat.admin_views import AdminTunjanganObatImportView, AdminTunjanganObatViewSet
from karyawan.admin_views import (
    AdminBaseGajiImportView,
    AdminGajiBulananImportView,
    AdminGajiKaryawanUpdateImportView,
    AdminKaryawanCreateView,
    AdminKaryawanDetailView,
    AdminKaryawanImportView,
    AdminKaryawanUpdateImportView,
    AdminKaryawanUpsertImportView,
    AdminLoginView,
    AdminMeView,
    AdminResetPasswordView,
)
from karyawan.portal_views import (
    PortalChangePasswordView,
    PortalLoginView,
    PortalMeView,
)
from karyawan.system_views import SystemKaryawanView
from karyawan.views import KaryawanViewSet
from liburan.admin_views import AdminLiburanImportView, AdminLiburanViewSet
from liburan.views import LiburanViewSet
from state_manager.views import (
    AdminStateClearView,
    AdminStateExportView,
    AdminStateImportView,
    AdminStateKaryawanExportView,
    AdminStateModelsView,
    AdminStateResetView,
)


router = DefaultRouter()
router.register('shifts', ShiftViewSet, basename='shift')
router.register('absensi', AbsensiViewSet, basename='absensi')
router.register('cuti', CutiViewSet, basename='cuti')
router.register('karyawan', KaryawanViewSet, basename='karyawan')
router.register('lokasi', LokasiViewSet, basename='lokasi')
router.register('liburan', LiburanViewSet, basename='liburan')

portal_router = DefaultRouter()
portal_router.register('cuti', PortalCutiViewSet, basename='portal-cuti')
portal_router.register('lembur', PortalLemburViewSet, basename='portal-lembur')
portal_router.register('absensi', PortalAbsensiViewSet, basename='portal-absensi')
portal_router.register('kehadiran', PortalKehadiranViewSet, basename='portal-kehadiran')

admin_router = DefaultRouter()
admin_router.register('cuti', AdminCutiViewSet, basename='admin-cuti')
admin_router.register('lembur', AdminLemburViewSet, basename='admin-lembur')
admin_router.register('dinas', AdminDinasViewSet, basename='admin-dinas')
admin_router.register('koreksi', AdminKoreksiViewSet, basename='admin-koreksi')
admin_router.register(
    'tunjangan-obat', AdminTunjanganObatViewSet, basename='admin-tunjangan-obat'
)
admin_router.register('liburan', AdminLiburanViewSet, basename='admin-liburan')
admin_router.register('lokasi', AdminLokasiViewSet, basename='admin-lokasi')


portal_urlpatterns = [
    path('portal/login/', PortalLoginView.as_view(), name='portal-login'),
    path('portal/me/', PortalMeView.as_view(), name='portal-me'),
    path(
        'portal/change-password/',
        PortalChangePasswordView.as_view(),
        name='portal-change-password',
    ),
    path(
        'portal/kalender-bersama/langganan/',
        LanggananListCreateView.as_view(),
        name='portal-kalender-bersama-langganan',
    ),
    path(
        'portal/kalender-bersama/langganan/<str:karyawan_id>/',
        LanggananDestroyView.as_view(),
        name='portal-kalender-bersama-langganan-detail',
    ),
    path(
        'portal/kalender-bersama/karyawan/',
        KaryawanSearchView.as_view(),
        name='portal-kalender-bersama-karyawan',
    ),
    path(
        'portal/kalender-bersama/notifikasi/',
        NotifikasiListView.as_view(),
        name='portal-kalender-bersama-notifikasi',
    ),
    path(
        'portal/kalender-bersama/notifikasi/<int:pk>/dismiss/',
        NotifikasiDismissView.as_view(),
        name='portal-kalender-bersama-notifikasi-dismiss',
    ),
    path(
        'portal/kalender-bersama/kalender/',
        KalenderView.as_view(),
        name='portal-kalender-bersama-kalender',
    ),
    path('portal/', include(portal_router.urls)),
]

admin_api_urlpatterns = [
    path('admin/login/', AdminLoginView.as_view(), name='admin-login'),
    path('admin/me/', AdminMeView.as_view(), name='admin-me'),
    path(
        'admin/karyawan/import/',
        AdminKaryawanImportView.as_view(),
        name='admin-karyawan-import',
    ),
    path(
        'admin/karyawan/import-update/',
        AdminKaryawanUpdateImportView.as_view(),
        name='admin-karyawan-import-update',
    ),
    path(
        'admin/karyawan/import-upsert/',
        AdminKaryawanUpsertImportView.as_view(),
        name='admin-karyawan-import-upsert',
    ),
    path(
        'admin/karyawan/',
        AdminKaryawanCreateView.as_view(),
        name='admin-karyawan-create',
    ),
    path(
        'admin/karyawan/<str:pk>/',
        AdminKaryawanDetailView.as_view(),
        name='admin-karyawan-detail',
    ),
    path(
        'admin/karyawan/<str:pk>/reset-password/',
        AdminResetPasswordView.as_view(),
        name='admin-reset-password',
    ),
    path(
        'admin/gaji/import-base-gaji/',
        AdminBaseGajiImportView.as_view(),
        name='admin-gaji-import-base-gaji',
    ),
    path(
        'admin/gaji/import-gaji-bulanan/',
        AdminGajiBulananImportView.as_view(),
        name='admin-gaji-import-gaji-bulanan',
    ),
    path(
        'admin/gaji/import-update/',
        AdminGajiKaryawanUpdateImportView.as_view(),
        name='admin-gaji-import-update',
    ),
    path(
        'admin/gaji/proses/',
        AdminProsesGajiView.as_view(),
        name='admin-gaji-proses',
    ),
    path(
        'admin/gaji/proses/<int:pk>/',
        AdminProsesGajiDetailView.as_view(),
        name='admin-gaji-proses-detail',
    ),
    path(
        'admin/gaji/export/',
        AdminGajiExportView.as_view(),
        name='admin-gaji-export',
    ),
    path(
        'admin/gaji/export-diagnostik/',
        AdminGajiDiagnostikExportView.as_view(),
        name='admin-gaji-export-diagnostik',
    ),
    path(
        'admin/gaji/karyawan/',
        AdminGajiKaryawanListView.as_view(),
        name='admin-gaji-karyawan',
    ),
    path(
        'admin/gaji/karyawan/<str:pk>/',
        AdminGajiKaryawanDetailView.as_view(),
        name='admin-gaji-karyawan-detail',
    ),
    path(
        'admin/gaji/',
        AdminGajiMonthView.as_view(),
        name='admin-gaji-month',
    ),
    path(
        'admin/koreksi/import/',
        AdminKoreksiImportView.as_view(),
        name='admin-koreksi-import',
    ),
    path(
        'admin/tunjangan-obat/import/',
        AdminTunjanganObatImportView.as_view(),
        name='admin-tunjangan-obat-import',
    ),
    path(
        'admin/absensi/import/',
        AdminAbsensiImportView.as_view(),
        name='admin-absensi-import',
    ),
    path(
        'admin/cuti/import/',
        AdminCutiTahunanImportView.as_view(),
        name='admin-cuti-import',
    ),
    path(
        'admin/cuti-sakit/import/',
        AdminCutiSakitImportView.as_view(),
        name='admin-cuti-sakit-import',
    ),
    path(
        'admin/izin-off/import/',
        AdminIzinOffImportView.as_view(),
        name='admin-izin-off-import',
    ),
    path(
        'admin/lembur/import/',
        AdminLemburImportView.as_view(),
        name='admin-lembur-import',
    ),
    path(
        'admin/dinas/import/',
        AdminDinasImportView.as_view(),
        name='admin-dinas-import',
    ),
    path(
        'admin/liburan/import/',
        AdminLiburanImportView.as_view(),
        name='admin-liburan-import',
    ),
    path(
        'admin/lokasi/import/',
        AdminLokasiImportView.as_view(),
        name='admin-lokasi-import',
    ),
    path(
        'admin/shift/import/',
        AdminShiftImportView.as_view(),
        name='admin-shift-import',
    ),
    path(
        'admin/state/export/',
        AdminStateExportView.as_view(),
        name='admin-state-export',
    ),
    path(
        'admin/state/karyawan/export/',
        AdminStateKaryawanExportView.as_view(),
        name='admin-state-karyawan-export',
    ),
    path(
        'admin/state/import/',
        AdminStateImportView.as_view(),
        name='admin-state-import',
    ),
    path(
        'admin/state/reset/',
        AdminStateResetView.as_view(),
        name='admin-state-reset',
    ),
    path(
        'admin/state/models/',
        AdminStateModelsView.as_view(),
        name='admin-state-models',
    ),
    path(
        'admin/state/clear/',
        AdminStateClearView.as_view(),
        name='admin-state-clear',
    ),
    path('admin/', include(admin_router.urls)),
]

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/system/karyawan/', SystemKaryawanView.as_view(), name='system-karyawan'),
    path('api/', include(portal_urlpatterns)),
    path('api/', include(admin_api_urlpatterns)),
    path('api/', include(router.urls)),
]
