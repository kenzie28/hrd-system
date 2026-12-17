export type HariKerja =
  | 'SENIN'
  | 'SELASA'
  | 'RABU'
  | 'KAMIS'
  | 'JUMAT'
  | 'SABTU'
  | 'MINGGU'

export interface Shift {
  id: number
  lokasi_kerja: string
  lokasi_kerja_nama: string
  hari: HariKerja
  hari_display: string
  jam_masuk: string
  jam_keluar: string
}

export interface ShiftImportError {
  row: number
  message: string
}

export interface ShiftImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: ShiftImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface Karyawan {
  karyawan_id: string
  nama: string
  jenis_kelamin: string
  tanggal_lahir: string | null
  tanggal_awal: string | null
  tanggal_kontrak_awal: string | null
  tanggal_kontrak_akhir: string | null
  status_kontrak: string
  lokasi_kerja: string | null
  jabatan: string
  percobaan_jabatan: boolean
  wilayah: string
  level: number
  cuti_tahunan: number
  status_k_tk: string
  akumulasi_lembur: number
  npwp: string
  no_bpjs: string
  no_kpj: string
  tanggal_kpj: string | null
}

export interface KaryawanWrite {
  karyawan_id: string
  nama: string
  jenis_kelamin?: string
  tanggal_lahir?: string | null
  tanggal_awal?: string | null
  tanggal_kontrak_awal?: string | null
  tanggal_kontrak_akhir?: string | null
  status_kontrak?: string
  lokasi_kerja?: string | null
  jabatan?: string
  percobaan_jabatan?: boolean
  wilayah?: string
  level: number
  cuti_tahunan?: number
  status_k_tk?: string
  npwp?: string
  no_bpjs?: string
  no_kpj?: string
  tanggal_kpj?: string | null
}

export interface KaryawanImportError {
  row: number
  message: string
}

export interface KaryawanImportResult {
  ok: boolean
  total_rows: number
  created: number
  updated: number
  errors: KaryawanImportError[]
  received_headers: string[]
  required_columns: string[]
  optional_columns: string[]
}

export interface Lokasi {
  id: string
  nama: string
}

export interface LokasiWrite {
  id: string
  nama: string
}

export interface LokasiImportError {
  row: number
  message: string
}

export interface LokasiImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: LokasiImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface Liburan {
  id: number
  nama: string
  tanggal: string
}

export interface LiburanImportError {
  row: number
  message: string
}

export interface LiburanImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: LiburanImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface Absensi {
  id: number
  karyawan_id: string
  karyawan_nama: string
  lokasi: string
  lokasi_nama: string
  tanggal: string
  jam_masuk: string
  durasi: string
  jam_keluar: string
  keluar_hari_offset: number
}

export interface AbsensiConflictGroup {
  karyawan_id: string
  karyawan_nama: string
  tanggal: string
  entries: Absensi[]
}

export interface AbsensiImportError {
  row: number
  message: string
}

export interface AbsensiImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: AbsensiImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface CutiImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: AbsensiImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface CatatanRekapAbsensi {
  id: number
  tanggal: string | null
  pesan: string
}

export interface RekapAbsensi {
  id: number
  month: string
  karyawan_id: string
  karyawan_nama: string
  hari_hadir: number
  hari_telat: number
  hari_alpa: number
  hari_keluar_cepat: number
  total_menit_telat: number
  total_menit_lembur: number
  catatan: CatatanRekapAbsensi[]
}

export type CutiTipe =
  | 'IZIN_OFF'
  | 'IZIN_TELAT'
  | 'IZIN_PULANG_CEPAT'
  | 'IZIN_LOKASI_BEDA'
  | 'CUTI_TAHUNAN'
  | 'CUTI_SAKIT'
  | 'CUTI_DUKA_CITA'
  | 'CUTI_MELAHIRKAN'
  | 'CUTI_ISTRI_MELAHIRKAN'
  | 'CUTI_MENIKAH'
  | 'CUTI_ANAK_MENIKAH'
  | 'CUTI_KHITANAN_ANAK'
  | 'CUTI_PEMBAPTISAN_ANAK'

export interface Cuti {
  id: number
  permohonan: number
  tanggal: string
  karyawan_id: string
  karyawan_nama: string
  tipe: CutiTipe
  tipe_display: string
  supervisor_nama: string | null
  sisa_cuti_tahunan: number | null
}

export interface RecordFilters {
  karyawan_id?: string
  bulan?: string
}

export interface AdminKaryawan {
  karyawan_id: string
  nama: string
  level: number
  must_change_password: boolean
}

export interface AdminLoginResponse {
  token: string
  karyawan: AdminKaryawan
}

export interface ChangePasswordResponse {
  token: string
  must_change_password: boolean
}

export type CutiStatus =
  | 'MENUNGGU_SUPERVISOR'
  | 'MENUNGGU_HRD'
  | 'DITOLAK'
  | 'DIBATALKAN'
  | 'APPROVED'
  | 'MENUNGGU_PEMBATALAN_SUPERVISOR'
  | 'MENUNGGU_PEMBATALAN_HRD'

export interface PermohonanCuti {
  id: number
  karyawan_id: string
  karyawan_nama: string
  tipe: CutiTipe
  tipe_display: string
  alasan: string
  tanggal_mulai: string
  tanggal_selesai: string
  jumlah_hari: number
  status: CutiStatus
  status_display: string
  supervisor: string | null
  supervisor_nama: string | null
  hrd_approver: string | null
  hrd_approver_nama: string | null
  can_batal: boolean
}

export type LemburStatus =
  | 'MENUNGGU_SUPERVISOR'
  | 'MENUNGGU_HRD'
  | 'DITOLAK'
  | 'DIBATALKAN'
  | 'APPROVED'

export interface PermohonanLembur {
  id: number
  karyawan_id: string
  karyawan_nama: string
  alasan: string
  tanggal: string
  status: LemburStatus
  status_display: string
  supervisor: string | null
  supervisor_nama: string | null
  hrd_approver: string | null
  hrd_approver_nama: string | null
}

export interface Dinas {
  id: number
  karyawan_id: string
  karyawan_nama: string
  tanggal: string
}

export type KoreksiTipe = 'ADMIN' | 'ABSENSI'

export interface Koreksi {
  id: number
  karyawan_id: string
  karyawan_nama: string
  tipe: KoreksiTipe
  tipe_display: string
  nominal: number
  tanggal: string
  memo: string
}

export interface KoreksiWrite {
  karyawan_id: string
  tipe: KoreksiTipe
  nominal: number
  tanggal: string
  memo: string
}

export interface KoreksiImportError {
  row: number
  message: string
}

export interface KoreksiImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: KoreksiImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface GajiKaryawan {
  karyawan_id: string
  nama: string
  level: number
  jabatan: string
  no_bpjs: string
  base_gaji: number
  gaji_bulanan: number
  target_gaji: number | null
  bca_transfer: number | null
  absensi_dihitung: boolean
  lembur_dibayar: boolean
  /** Upah lembur per jam. Always 0 when lembur_dibayar is false. */
  rate_lembur: number
}

export type ProsesGajiStatus = 'pending' | 'running' | 'succeeded' | 'failed'

export interface ProsesGajiJob {
  id: number
  periode: string
  bulan: string
  status: ProsesGajiStatus
  total: number
  processed: number
  message: string
}

export interface TunjanganObat {
  id: number
  karyawan_id: string
  karyawan_nama: string
  nominal: number
  bulan: string
}

export interface TunjanganObatImportError {
  row: number
  message: string
}

export interface TunjanganObatImportResult {
  ok: boolean
  total_rows: number
  created: number
  errors: TunjanganObatImportError[]
  received_headers: string[]
  required_columns: string[]
}

export interface StateImportError {
  row: number
  message: string
}

export interface StateImportResult {
  ok: boolean
  counts: Record<string, number>
  errors: StateImportError[]
}

export interface StateModelOption {
  id: string
  label: string
}

export interface StateClearResult {
  deleted: Record<string, number>
}
