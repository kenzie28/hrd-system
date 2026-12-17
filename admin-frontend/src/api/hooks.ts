import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { api } from './client'
import type {
  Absensi,
  AbsensiConflictGroup,
  AbsensiImportResult,
  CutiImportResult,
  RekapAbsensi,
  Cuti,
  Dinas,
  GajiKaryawan,
  Karyawan,
  Koreksi,
  KoreksiImportResult,
  KoreksiWrite,
  TunjanganObat,
  TunjanganObatImportResult,
  ProsesGajiJob,
  StateClearResult,
  StateImportResult,
  StateModelOption,
  KaryawanImportResult,
  KaryawanWrite,
  Liburan,
  LiburanImportResult,
  Lokasi,
  LokasiImportResult,
  LokasiWrite,
  PermohonanCuti,
  PermohonanLembur,
  RecordFilters,
  Shift,
  ShiftImportResult,
} from './types'

function filterParams(filters?: RecordFilters) {
  return {
    karyawan_id: filters?.karyawan_id,
    bulan: filters?.bulan,
  }
}

export function useKaryawan() {
  return useQuery({
    queryKey: ['karyawan'],
    queryFn: async () => (await api.get<Karyawan[]>('/karyawan/')).data,
  })
}

export function useKaryawanCreate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: KaryawanWrite) =>
      api.post<Karyawan>('/admin/karyawan/', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['karyawan'] })
    },
  })
}

export function useKaryawanUpdate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ karyawan_id, ...data }: Partial<KaryawanWrite> & { karyawan_id: string }) =>
      api.patch<Karyawan>(`/admin/karyawan/${karyawan_id}/`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['karyawan'] })
    },
  })
}

export function useKaryawanDelete() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (karyawanId: string) => api.delete(`/admin/karyawan/${karyawanId}/`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['karyawan'] })
    },
  })
}

function normalizeKaryawanImportResult(
  data: Partial<KaryawanImportResult> & { ok?: boolean },
): KaryawanImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    updated: data.updated ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
    optional_columns: Array.isArray(data.optional_columns) ? data.optional_columns : [],
  }
}

function isKaryawanImportResult(data: unknown): data is KaryawanImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data
}

function karyawanImportFailure(message: string): KaryawanImportResult {
  return normalizeKaryawanImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseKaryawanImportError(err: unknown): KaryawanImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isKaryawanImportResult(data)) {
      return normalizeKaryawanImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return karyawanImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return karyawanImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return karyawanImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return karyawanImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return karyawanImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return karyawanImportFailure(err.message)
    }
  }
  return karyawanImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useKaryawanImport() {
  return useKaryawanCsvImport('/admin/karyawan/import/')
}

export function useKaryawanUpdateImport() {
  return useKaryawanCsvImport('/admin/karyawan/import-update/')
}

export function useBaseGajiImport() {
  return useKaryawanCsvImport('/admin/gaji/import-base-gaji/', [['gaji-karyawan']])
}

export function useGajiBulananImport() {
  return useKaryawanCsvImport('/admin/gaji/import-gaji-bulanan/', [['gaji-karyawan']])
}

export function useGajiKaryawanUpdateImport() {
  return useKaryawanCsvImport('/admin/gaji/import-update/', [['gaji-karyawan']])
}

export function useGajiKaryawan() {
  return useQuery({
    queryKey: ['gaji-karyawan'],
    queryFn: async () =>
      (await api.get<GajiKaryawan[]>('/admin/gaji/karyawan/')).data,
  })
}

export function useUpdateGajiKaryawan() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      karyawan_id,
      ...patch
    }: { karyawan_id: string } & Partial<Omit<GajiKaryawan, 'karyawan_id'>>) =>
      api
        .patch<GajiKaryawan>(`/admin/gaji/karyawan/${karyawan_id}/`, patch)
        .then((response) => response.data),
    onSuccess: (row) => {
      qc.setQueryData<GajiKaryawan[]>(['gaji-karyawan'], (current) =>
        current?.map((item) => (item.karyawan_id === row.karyawan_id ? row : item)),
      )
    },
  })
}

/** Months Proses Gaji may run for, as YYYY-MM. `null` until a month is processed. */
export function useProsesGajiBulan() {
  return useQuery({
    queryKey: ['proses-gaji-bulan'],
    queryFn: async () =>
      (await api.get<{ bulan: string[] | null }>('/admin/gaji/proses/')).data.bulan,
  })
}

export function useProsesGaji() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (bulan: string) =>
      api.post<ProsesGajiJob>('/admin/gaji/proses/', { bulan }).then((response) => response.data),
    onSuccess: (job) => {
      qc.setQueryData(['proses-gaji', job.id], job)
    },
  })
}

export function useProsesGajiJob(jobId: number | null) {
  return useQuery({
    queryKey: ['proses-gaji', jobId],
    queryFn: async () =>
      (await api.get<ProsesGajiJob>(`/admin/gaji/proses/${jobId}/`)).data,
    enabled: jobId != null,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      if (status === 'succeeded' || status === 'failed') return false
      return 1000
    },
  })
}

export function useGajiMonthReady(bulan: string) {
  return useQuery({
    queryKey: ['gaji-ready', bulan],
    queryFn: async () =>
      (await api.get<{ bulan: string; count: number }>('/admin/gaji/', { params: { bulan } })).data,
  })
}

export function useGajiExport() {
  return useMutation({
    mutationFn: async (bulan: string) => {
      try {
        const response = await api.get<Blob>('/admin/gaji/export/', {
          params: { bulan },
          responseType: 'blob',
        })
        const [year, month] = bulan.split('-')
        const filename =
          filenameFromDisposition(response.headers['content-disposition']) ??
          `Bank-Transfer-${month}-${year}.xlsx`
        return { blob: response.data, filename }
      } catch (err) {
        throw new Error(await messageFromAxiosError(err))
      }
    },
  })
}

export function useGajiDiagnostikExport() {
  return useMutation({
    mutationFn: async (bulan: string) => {
      try {
        const response = await api.get<Blob>('/admin/gaji/export-diagnostik/', {
          params: { bulan },
          responseType: 'blob',
        })
        const filename =
          filenameFromDisposition(response.headers['content-disposition']) ??
          `gaji-diagnostik-${bulan}.xlsx`
        return { blob: response.data, filename }
      } catch (err) {
        throw new Error(await messageFromAxiosError(err))
      }
    },
  })
}

function useKaryawanCsvImport(path: string, extraKeys: string[][] = []) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<KaryawanImportResult>(path, formData)
        return normalizeKaryawanImportResult(response.data)
      } catch (err) {
        return parseKaryawanImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['karyawan'] })
        for (const key of extraKeys) {
          qc.invalidateQueries({ queryKey: key })
        }
      }
    },
  })
}

export function useKaryawanUpsertImport() {
  return useKaryawanCsvImport('/admin/karyawan/import-upsert/', [['lokasi']])
}

export function useLokasi() {
  return useQuery({
    queryKey: ['lokasi'],
    queryFn: async () => (await api.get<Lokasi[]>('/lokasi/')).data,
  })
}

export function useLokasiCreate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: LokasiWrite) =>
      api.post<Lokasi>('/admin/lokasi/', data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['lokasi'] })
    },
  })
}

export function useLokasiUpdate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...data }: Partial<LokasiWrite> & { id: string }) =>
      api.patch<Lokasi>(`/admin/lokasi/${id}/`, data).then((r) => r.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['lokasi'] })
    },
  })
}

export function useLokasiDelete() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/admin/lokasi/${id}/`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['lokasi'] })
    },
  })
}

function normalizeLokasiImportResult(
  data: Partial<LokasiImportResult> & { ok?: boolean },
): LokasiImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
  }
}

function isLokasiImportResult(data: unknown): data is LokasiImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data
}

function lokasiImportFailure(message: string): LokasiImportResult {
  return normalizeLokasiImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseLokasiImportError(err: unknown): LokasiImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isLokasiImportResult(data)) {
      return normalizeLokasiImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return lokasiImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return lokasiImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return lokasiImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return lokasiImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return lokasiImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return lokasiImportFailure(err.message)
    }
  }
  return lokasiImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useLokasiImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<LokasiImportResult>(
          '/admin/lokasi/import/',
          formData,
        )
        return normalizeLokasiImportResult(response.data)
      } catch (err) {
        return parseLokasiImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['lokasi'] })
      }
    },
  })
}

export function useLiburan(filters?: { bulan?: string }) {
  return useQuery({
    queryKey: ['admin-liburan', filters],
    queryFn: async () =>
      (
        await api.get<Liburan[]>('/admin/liburan/', {
          params: { bulan: filters?.bulan },
        })
      ).data,
  })
}

export function useLiburanMutations() {
  const qc = useQueryClient()
  const invalidate = () => qc.invalidateQueries({ queryKey: ['admin-liburan'] })

  const create = useMutation({
    mutationFn: (data: Omit<Liburan, 'id'>) => api.post('/admin/liburan/', data),
    onSuccess: invalidate,
  })
  const update = useMutation({
    mutationFn: ({ id, ...data }: Liburan) => api.patch(`/admin/liburan/${id}/`, data),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/admin/liburan/${id}/`),
    onSuccess: invalidate,
  })
  return { create, update, remove }
}

function normalizeLiburanImportResult(
  data: Partial<LiburanImportResult> & { ok?: boolean },
): LiburanImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
  }
}

function isLiburanImportResult(data: unknown): data is LiburanImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data
}

function liburanImportFailure(message: string): LiburanImportResult {
  return normalizeLiburanImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseLiburanImportError(err: unknown): LiburanImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isLiburanImportResult(data)) {
      return normalizeLiburanImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return liburanImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return liburanImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return liburanImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return liburanImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return liburanImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return liburanImportFailure(err.message)
    }
  }
  return liburanImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useLiburanImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<LiburanImportResult>(
          '/admin/liburan/import/',
          formData,
        )
        return normalizeLiburanImportResult(response.data)
      } catch (err) {
        return parseLiburanImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['admin-liburan'] })
      }
    },
  })
}

// ---- Shift (per lokasi kerja) ----

export function useShifts(lokasiKerja?: string) {
  return useQuery({
    queryKey: ['shifts', lokasiKerja],
    queryFn: async () =>
      (
        await api.get<Shift[]>('/shifts/', {
          params: { lokasi_kerja: lokasiKerja },
        })
      ).data,
    enabled: lokasiKerja != null,
  })
}

export function useShiftMutations() {
  const qc = useQueryClient()
  const invalidate = () => qc.invalidateQueries({ queryKey: ['shifts'] })

  const create = useMutation({
    mutationFn: (data: Omit<Shift, 'id' | 'lokasi_kerja_nama' | 'hari_display'>) =>
      api.post('/shifts/', data),
    onSuccess: invalidate,
  })
  const update = useMutation({
    mutationFn: ({ id, ...data }: Omit<Shift, 'lokasi_kerja_nama' | 'hari_display'>) =>
      api.patch(`/shifts/${id}/`, data),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/shifts/${id}/`),
    onSuccess: invalidate,
  })
  return { create, update, remove }
}

function normalizeShiftImportResult(
  data: Partial<ShiftImportResult> & { ok?: boolean },
): ShiftImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
  }
}

function isShiftImportResult(data: unknown): data is ShiftImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data
}

function shiftImportFailure(message: string): ShiftImportResult {
  return normalizeShiftImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseShiftImportError(err: unknown): ShiftImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isShiftImportResult(data)) {
      return normalizeShiftImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return shiftImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return shiftImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return shiftImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return shiftImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return shiftImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return shiftImportFailure(err.message)
    }
  }
  return shiftImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useShiftImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<ShiftImportResult>(
          '/admin/shift/import/',
          formData,
        )
        return normalizeShiftImportResult(response.data)
      } catch (err) {
        return parseShiftImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['shifts'] })
      }
    },
  })
}

// ---- Absensi ----

export function useAbsensi(filters?: RecordFilters) {
  return useQuery({
    queryKey: ['absensi', filters],
    queryFn: async () =>
      (await api.get<Absensi[]>('/absensi/', { params: filterParams(filters) })).data,
    enabled: filters?.karyawan_id != null,
  })
}

export interface AbsensiUpdatePayload {
  id: number
  lokasi: string
  jam_masuk: string
  durasi: string
}

interface AbsensiResolvePayload {
  id: number
  jam_masuk: string
  durasi: string
}

export function useAbsensiMutations() {
  const qc = useQueryClient()
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['absensi'] })
    qc.invalidateQueries({ queryKey: ['absensi-conflicts'] })
  }

  const update = useMutation({
    mutationFn: ({ id, ...data }: AbsensiUpdatePayload) =>
      api.patch(`/absensi/${id}/`, data),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/absensi/${id}/`),
    onSuccess: invalidate,
  })
  return { update, remove }
}

function normalizeAbsensiImportResult(
  data: Partial<AbsensiImportResult> & { ok?: boolean },
): AbsensiImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
  }
}

function isAbsensiImportResult(data: unknown): data is AbsensiImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data
}

function absensiImportFailure(message: string): AbsensiImportResult {
  return normalizeAbsensiImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseAbsensiImportError(err: unknown): AbsensiImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isAbsensiImportResult(data)) {
      return normalizeAbsensiImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return absensiImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return absensiImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return absensiImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return absensiImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return absensiImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return absensiImportFailure(err.message)
    }
  }
  return absensiImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useAbsensiImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<AbsensiImportResult>(
          '/admin/absensi/import/',
          formData,
        )
        return normalizeAbsensiImportResult(response.data)
      } catch (err) {
        return parseAbsensiImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['absensi'] })
        qc.invalidateQueries({ queryKey: ['absensi-conflicts'] })
      }
    },
  })
}

function useCsvImport(path: string, queryKeys: string[][]) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }): Promise<CutiImportResult> => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<CutiImportResult>(path, formData)
        return normalizeAbsensiImportResult(response.data)
      } catch (err) {
        return parseAbsensiImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        for (const queryKey of queryKeys) {
          qc.invalidateQueries({ queryKey })
        }
      }
    },
  })
}

export function useCutiImport() {
  return useCsvImport('/admin/cuti/import/', [
    ['cuti'],
    ['pending-cuti'],
    ['karyawan'],
  ])
}

export function useCutiSakitImport() {
  return useCsvImport('/admin/cuti-sakit/import/', [
    ['cuti'],
    ['pending-cuti'],
    ['karyawan'],
  ])
}

export function useIzinOffImport() {
  return useCsvImport('/admin/izin-off/import/', [
    ['cuti'],
    ['pending-cuti'],
    ['karyawan'],
  ])
}

export function useLemburImport() {
  return useCsvImport('/admin/lembur/import/', [
    ['admin-lembur'],
    ['admin-lembur-list'],
    ['rekap-absensi'],
  ])
}

export function useDinasImport() {
  return useCsvImport('/admin/dinas/import/', [['admin-dinas']])
}

// ---- Absensi conflicts (duplicate clock-in/out on the same day) ----

export function useAbsensiConflicts() {
  return useQuery({
    queryKey: ['absensi-conflicts'],
    queryFn: async () =>
      (await api.get<AbsensiConflictGroup[]>('/absensi/conflicts/')).data,
  })
}

export function useAbsensiConflictMutations() {
  const qc = useQueryClient()
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['absensi-conflicts'] })
    qc.invalidateQueries({ queryKey: ['absensi'] })
  }

  const resolve = useMutation({
    mutationFn: ({ id, ...data }: AbsensiResolvePayload) =>
      api.post<Absensi>(`/absensi/${id}/resolve_conflict/`, data),
    onSuccess: invalidate,
  })
  return { resolve }
}

export function useRekapAbsensi(bulan: string) {
  return useQuery({
    queryKey: ['rekap-absensi', bulan],
    queryFn: async () =>
      (await api.get<RekapAbsensi[]>('/absensi/rekap/', { params: { bulan } })).data,
  })
}

// ---- Cuti (read-only) ----

export function useCuti(filters?: RecordFilters) {
  return useQuery({
    queryKey: ['cuti', filters],
    queryFn: async () =>
      (await api.get<Cuti[]>('/cuti/', { params: filterParams(filters) })).data,
  })
}

// ---- HRD Cuti Approval ----

export function usePendingCuti() {
  return useQuery({
    queryKey: ['admin-cuti'],
    queryFn: async () =>
      (await api.get<PermohonanCuti[]>('/admin/cuti/')).data,
  })
}

export function useCutiApprovalMutations() {
  const qc = useQueryClient()
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['admin-cuti'] })
    qc.invalidateQueries({ queryKey: ['cuti'] })
  }

  const approve = useMutation({
    mutationFn: (id: number) => api.post(`/admin/cuti/${id}/approve/`),
    onSuccess: invalidate,
  })
  const reject = useMutation({
    mutationFn: (id: number) => api.post(`/admin/cuti/${id}/reject/`),
    onSuccess: invalidate,
  })
  return { approve, reject }
}

// ---- HRD Lembur Approval ----

export function useLembur(filters?: RecordFilters, enabled = true) {
  return useQuery({
    queryKey: ['admin-lembur-list', filters],
    queryFn: async () =>
      (
        await api.get<PermohonanLembur[]>('/admin/lembur/', {
          params: { status: 'APPROVED', ...filterParams(filters) },
        })
      ).data,
    enabled,
  })
}

export function usePendingLembur() {
  return useQuery({
    queryKey: ['admin-lembur'],
    queryFn: async () =>
      (await api.get<PermohonanLembur[]>('/admin/lembur/')).data,
  })
}

export function useLemburApprovalMutations() {
  const qc = useQueryClient()
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['admin-lembur'] })
    qc.invalidateQueries({ queryKey: ['admin-lembur-list'] })
  }

  const approve = useMutation({
    mutationFn: (id: number) => api.post(`/admin/lembur/${id}/approve/`),
    onSuccess: invalidate,
  })
  const reject = useMutation({
    mutationFn: (id: number) => api.post(`/admin/lembur/${id}/reject/`),
    onSuccess: invalidate,
  })
  return { approve, reject }
}

export interface LemburDayPayload {
  karyawan_id: string
  tanggal: string
}

export interface DinasRangePayload {
  karyawan_id: string
  tanggal_mulai: string
  tanggal_selesai: string
}

export interface DinasRangeResult {
  created: number
  skipped: number
  tanggal_mulai: string
  tanggal_selesai: string
}

export function useDinas(filters?: RecordFilters, enabled = true) {
  return useQuery({
    queryKey: ['admin-dinas', filters],
    queryFn: async () =>
      (await api.get<Dinas[]>('/admin/dinas/', { params: filterParams(filters) })).data,
    enabled,
  })
}

export function useCreateDinasRange() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: DinasRangePayload) =>
      api.post<DinasRangeResult>('/admin/dinas/range/', data).then((response) => response.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-dinas'] }),
  })
}

export function useDeleteDinas() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.delete(`/admin/dinas/${id}/`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-dinas'] }),
  })
}

export function useLemburDayMutations() {
  const qc = useQueryClient()
  const invalidate = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ['admin-lembur'] }),
      qc.invalidateQueries({ queryKey: ['admin-lembur-list'] }),
      qc.invalidateQueries({ queryKey: ['rekap-absensi'] }),
    ])

  const add = useMutation({
    mutationFn: (data: LemburDayPayload) => api.post('/admin/lembur/add/', data),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (data: LemburDayPayload) => api.post('/admin/lembur/remove/', data),
    onSuccess: invalidate,
  })
  return { add, remove }
}

// ---- Koreksi ----

export function useKoreksi(filters?: RecordFilters) {
  return useQuery({
    queryKey: ['admin-koreksi', filters],
    queryFn: async () =>
      (await api.get<Koreksi[]>('/admin/koreksi/', { params: filterParams(filters) })).data,
  })
}

export function useKoreksiMutations() {
  const qc = useQueryClient()
  const invalidate = () => qc.invalidateQueries({ queryKey: ['admin-koreksi'] })

  const create = useMutation({
    mutationFn: (data: KoreksiWrite) => api.post('/admin/koreksi/', data),
    onSuccess: invalidate,
  })
  const update = useMutation({
    mutationFn: ({ id, ...data }: KoreksiWrite & { id: number }) =>
      api.patch(`/admin/koreksi/${id}/`, data),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/admin/koreksi/${id}/`),
    onSuccess: invalidate,
  })
  return { create, update, remove }
}

function normalizeKoreksiImportResult(
  data: Partial<KoreksiImportResult> & { ok?: boolean },
): KoreksiImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
  }
}

function isKoreksiImportResult(data: unknown): data is KoreksiImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data && 'created' in data
}

function koreksiImportFailure(message: string): KoreksiImportResult {
  return normalizeKoreksiImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseKoreksiImportError(err: unknown): KoreksiImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isKoreksiImportResult(data)) {
      return normalizeKoreksiImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return koreksiImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return koreksiImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return koreksiImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return koreksiImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return koreksiImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return koreksiImportFailure(err.message)
    }
  }
  return koreksiImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useKoreksiImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<KoreksiImportResult>(
          '/admin/koreksi/import/',
          formData,
        )
        return normalizeKoreksiImportResult(response.data)
      } catch (err) {
        return parseKoreksiImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['admin-koreksi'] })
      }
    },
  })
}

// ---- Tunjangan Obat ----

export function useTunjanganObat(filters?: RecordFilters) {
  return useQuery({
    queryKey: ['admin-tunjangan-obat', filters],
    queryFn: async () =>
      (
        await api.get<TunjanganObat[]>('/admin/tunjangan-obat/', {
          params: filterParams(filters),
        })
      ).data,
  })
}

function normalizeTunjanganObatImportResult(
  data: Partial<TunjanganObatImportResult> & { ok?: boolean },
): TunjanganObatImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []

  return {
    ok: Boolean(data.ok),
    total_rows: data.total_rows ?? 0,
    created: data.created ?? 0,
    errors,
    received_headers: Array.isArray(data.received_headers) ? data.received_headers : [],
    required_columns: Array.isArray(data.required_columns) ? data.required_columns : [],
  }
}

function isTunjanganObatImportResult(data: unknown): data is TunjanganObatImportResult {
  return typeof data === 'object' && data !== null && 'errors' in data && 'created' in data
}

function tunjanganObatImportFailure(message: string): TunjanganObatImportResult {
  return normalizeTunjanganObatImportResult({
    ok: false,
    errors: [{ row: 0, message }],
  })
}

function parseTunjanganObatImportError(err: unknown): TunjanganObatImportResult {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data
    if (isTunjanganObatImportResult(data)) {
      return normalizeTunjanganObatImportResult(data)
    }
    if (typeof data === 'string' && data.trim()) {
      return tunjanganObatImportFailure(data)
    }
    if (typeof data === 'object' && data !== null) {
      const record = data as Record<string, unknown>
      if (typeof record.detail === 'string' && record.detail) {
        return tunjanganObatImportFailure(record.detail)
      }
      if (Array.isArray(record.detail)) {
        return tunjanganObatImportFailure(record.detail.map(String).join(' '))
      }
      if (typeof record.message === 'string' && record.message) {
        return tunjanganObatImportFailure(record.message)
      }
    }
    if (err.response?.status) {
      return tunjanganObatImportFailure(
        `Server mengembalikan status ${err.response.status}. Periksa koneksi atau hubungi admin.`,
      )
    }
    if (err.message) {
      return tunjanganObatImportFailure(err.message)
    }
  }
  return tunjanganObatImportFailure('Gagal mengunggah file CSV. Periksa koneksi atau coba lagi.')
}

export function useTunjanganObatImport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file }: { file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      try {
        const response = await api.post<TunjanganObatImportResult>(
          '/admin/tunjangan-obat/import/',
          formData,
        )
        return normalizeTunjanganObatImportResult(response.data)
      } catch (err) {
        return parseTunjanganObatImportError(err)
      }
    },
    onSuccess: (result) => {
      if (result.ok) {
        qc.invalidateQueries({ queryKey: ['admin-tunjangan-obat'] })
      }
    },
  })
}

// ---- Reset Password ----

export function useResetPassword() {
  return useMutation({
    mutationFn: (karyawanId: string) =>
      api.post(`/admin/karyawan/${karyawanId}/reset-password/`).then((r) => r.data),
  })
}

const STATE_PASSWORD_HEADER = 'X-State-Manager-Password'

function filenameFromDisposition(header: string | undefined): string | null {
  if (!header) return null
  const utfMatch = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (utfMatch?.[1]) {
    try {
      return decodeURIComponent(utfMatch[1])
    } catch {
      return utfMatch[1]
    }
  }
  const plainMatch = /filename="?([^";]+)"?/i.exec(header)
  return plainMatch?.[1] ?? null
}

async function messageFromAxiosError(err: unknown): Promise<string> {
  if (!axios.isAxiosError(err)) {
    return 'Terjadi kesalahan.'
  }
  const data = err.response?.data
  if (typeof Blob !== 'undefined' && data instanceof Blob) {
    const text = await data.text()
    try {
      const json = JSON.parse(text) as { detail?: unknown }
      if (typeof json.detail === 'string' && json.detail) return json.detail
    } catch {
      if (text.trim()) return text
    }
  } else if (typeof data === 'object' && data !== null) {
    const record = data as { detail?: unknown }
    if (typeof record.detail === 'string' && record.detail) return record.detail
  }
  if (err.response?.status === 403) {
    return 'Kata sandi State Manager tidak valid.'
  }
  if (err.message) return err.message
  return 'Terjadi kesalahan.'
}

function emptyStateImportResult(message: string): StateImportResult {
  return { ok: false, counts: {}, errors: [{ row: 0, message }] }
}

function normalizeStateImportResult(data: Partial<StateImportResult>): StateImportResult {
  const errors = Array.isArray(data.errors)
    ? data.errors.map((e) => ({
        row: typeof e?.row === 'number' ? e.row : 0,
        message: String(e?.message ?? 'Error tidak diketahui.'),
      }))
    : []
  return {
    ok: Boolean(data.ok) && errors.length === 0,
    counts: data.counts && typeof data.counts === 'object' ? data.counts : {},
    errors,
  }
}

export function useStateExport() {
  return useMutation({
    mutationFn: async ({ password }: { password: string }) => {
      const response = await api.get<Blob>('/admin/state/export/', {
        params: { password },
        headers: { [STATE_PASSWORD_HEADER]: password },
        responseType: 'blob',
      })
      const filename =
        filenameFromDisposition(response.headers['content-disposition']) ??
        'hrd-state.csv'
      return { blob: response.data, filename }
    },
  })
}

export function useStateKaryawanExport() {
  return useMutation({
    mutationFn: async ({ password }: { password: string }) => {
      const response = await api.get<Blob>('/admin/state/karyawan/export/', {
        params: { password },
        headers: { [STATE_PASSWORD_HEADER]: password },
        responseType: 'blob',
      })
      const filename =
        filenameFromDisposition(response.headers['content-disposition']) ??
        'karyawan.csv'
      return { blob: response.data, filename }
    },
  })
}

export function useStateImport() {
  return useMutation({
    mutationFn: async ({ file, password }: { file: File; password: string }) => {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('password', password)
      try {
        const response = await api.post<StateImportResult>('/admin/state/import/', formData, {
          headers: { [STATE_PASSWORD_HEADER]: password },
        })
        return normalizeStateImportResult(response.data)
      } catch (err) {
        if (axios.isAxiosError(err)) {
          const data = err.response?.data
          if (data && typeof data === 'object' && 'errors' in data) {
            return normalizeStateImportResult(data as StateImportResult)
          }
        }
        return emptyStateImportResult(await messageFromAxiosError(err))
      }
    },
  })
}

export function useStateReset() {
  return useMutation({
    mutationFn: async ({ password }: { password: string }) => {
      const response = await api.post<{ detail: string }>(
        '/admin/state/reset/',
        { password },
        { headers: { [STATE_PASSWORD_HEADER]: password } },
      )
      return response.data
    },
  })
}

export function useStateModels(password: string, enabled: boolean) {
  return useQuery({
    queryKey: ['state-models'],
    enabled: enabled && password.length > 0,
    queryFn: async () => {
      const response = await api.get<{ models: StateModelOption[] }>('/admin/state/models/', {
        headers: { [STATE_PASSWORD_HEADER]: password },
      })
      return response.data.models
    },
  })
}

export function useStateClear() {
  return useMutation({
    mutationFn: async ({ password, tables }: { password: string; tables: string[] }) => {
      const response = await api.post<StateClearResult>(
        '/admin/state/clear/',
        { tables, password },
        { headers: { [STATE_PASSWORD_HEADER]: password } },
      )
      return response.data
    },
  })
}
