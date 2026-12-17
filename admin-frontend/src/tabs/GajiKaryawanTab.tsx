import { useMemo, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { EditOutlined, ExclamationCircleFilled, FilterOutlined } from '@ant-design/icons'
import {
  App,
  Alert,
  Badge,
  Button,
  Checkbox,
  Col,
  Divider,
  Form,
  Input,
  InputNumber,
  Modal,
  Popover,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import type { GetRef } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import axios from 'axios'
import { useGajiKaryawan, useUpdateGajiKaryawan } from '../api/hooks'
import type { GajiKaryawan } from '../api/types'
import { formatCurrency } from '../constants'

const LEVEL_OPTIONS = Array.from({ length: 10 }, (_, level) => ({
  value: level,
  label: String(level),
}))

const ABSENSI_OPTIONS = [
  { value: 'ya', label: 'Ya' },
  { value: 'tidak', label: 'Tidak' },
]

const FIELD_LABELS = {
  karyawan_id: 'ID Karyawan',
  nama: 'Nama',
  level: 'Level',
  jabatan: 'Jabatan',
  no_bpjs: 'No. BPJS',
  base_gaji: 'Base Gaji',
  gaji_bulanan: 'Gaji Bulanan',
  target_gaji: 'Target Gaji',
  bca_transfer: 'BCA Transfer',
  absensi_dihitung: 'Absensi dihitung',
  lembur_dibayar: 'Lembur dibayar',
  rate_lembur: 'Rate Lembur (per jam)',
} as const

const RATE_KOSONG_LABEL = 'Rate lembur belum diisi'

interface GajiKaryawanFilters {
  karyawan_id: string
  nama: string
  level: number[]
  jabatan: string
  no_bpjs: string
  baseMin: number | null
  baseMax: number | null
  bulananMin: number | null
  bulananMax: number | null
  targetMin: number | null
  targetMax: number | null
  bcaMin: number | null
  bcaMax: number | null
  absensi: Array<'ya' | 'tidak'>
  rateKosong: boolean
}

interface GajiKaryawanFormValues {
  nama: string
  level: number
  jabatan?: string
  no_bpjs?: string
  base_gaji: number | null
  gaji_bulanan: number | null
  target_gaji: number | null
  bca_transfer: number | null
  absensi_dihitung: boolean
  lembur_dibayar: boolean
  rate_lembur: number | null
}

/** Paid lembur with rate 0 pays nothing, so the admin is asked to set the rate. */
function needsRateLembur(row: GajiKaryawan) {
  return row.lembur_dibayar && row.rate_lembur === 0
}

function emptyFilters(): GajiKaryawanFilters {
  return {
    karyawan_id: '',
    nama: '',
    level: [],
    jabatan: '',
    no_bpjs: '',
    baseMin: null,
    baseMax: null,
    bulananMin: null,
    bulananMax: null,
    targetMin: null,
    targetMax: null,
    bcaMin: null,
    bcaMax: null,
    absensi: [],
    rateKosong: false,
  }
}

function includesText(value: string, query: string) {
  const needle = query.trim().toLowerCase()
  if (!needle) return true
  return value.toLowerCase().includes(needle)
}

function inRange(value: number, min: number | null, max: number | null) {
  if (min != null && value < min) return false
  if (max != null && value > max) return false
  return true
}

function inNullableRange(value: number | null, min: number | null, max: number | null) {
  if (min == null && max == null) return true
  if (value == null) return false
  return inRange(value, min, max)
}

function moneyOrBlank(value: number | null) {
  return value == null ? '—' : formatCurrency(value)
}

function rangeInvalid(min: number | null, max: number | null) {
  return min != null && max != null && min > max
}

function rangeLabel(
  min: number | null,
  max: number | null,
  format: (value: number) => string = String,
) {
  if (min != null && max != null) return `${format(min)} – ${format(max)}`
  if (min != null) return `≥ ${format(min)}`
  if (max != null) return `≤ ${format(max)}`
  return ''
}

function toNumberOrNull(value: number | string | null): number | null {
  if (value == null || value === '') return null
  const number = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(number) ? number : null
}

function countActiveFilters(filters: GajiKaryawanFilters) {
  let count = 0
  if (filters.karyawan_id.trim()) count += 1
  if (filters.nama.trim()) count += 1
  if (filters.level.length > 0) count += 1
  if (filters.jabatan.trim()) count += 1
  if (filters.no_bpjs.trim()) count += 1
  if (filters.baseMin != null || filters.baseMax != null) count += 1
  if (filters.bulananMin != null || filters.bulananMax != null) count += 1
  if (filters.targetMin != null || filters.targetMax != null) count += 1
  if (filters.bcaMin != null || filters.bcaMax != null) count += 1
  if (filters.absensi.length > 0) count += 1
  if (filters.rateKosong) count += 1
  return count
}

function blank(value: string) {
  return value.trim() ? value : '—'
}

function errorMessage(err: unknown) {
  if (axios.isAxiosError(err)) {
    const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail
    if (typeof detail === 'string' && detail) return detail
  }
  return 'Gagal menyimpan karyawan.'
}

function integerRule(label: string) {
  return {
    validator: (_: unknown, value: number | null) => {
      if (value == null) return Promise.reject(new Error(`${label} wajib diisi`))
      if (!Number.isInteger(value) || value < 0) {
        return Promise.reject(new Error(`${label} harus bilangan bulat non-negatif`))
      }
      return Promise.resolve()
    },
  }
}

function optionalIntegerRule(label: string) {
  return {
    validator: (_: unknown, value: number | null) => {
      if (value == null) return Promise.resolve()
      if (!Number.isInteger(value) || value < 0) {
        return Promise.reject(new Error(`${label} harus bilangan bulat non-negatif`))
      }
      return Promise.resolve()
    },
  }
}

function TextFilter({
  label,
  value,
  onChange,
}: {
  label: string
  value: string
  onChange: (value: string) => void
}) {
  return (
    <div>
      <Typography.Text style={{ fontSize: 12 }}>{label}</Typography.Text>
      <Input
        size="small"
        allowClear
        placeholder="Mengandung"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        style={{ marginTop: 4 }}
      />
    </div>
  )
}

function RangeFilter({
  label,
  min,
  max,
  onChange,
}: {
  label: string
  min: number | null
  max: number | null
  onChange: (min: number | null, max: number | null) => void
}) {
  return (
    <div>
      <Typography.Text style={{ fontSize: 12 }}>{label}</Typography.Text>
      <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
        <InputNumber
          size="small"
          min={0}
          precision={0}
          controls={false}
          placeholder="Min"
          value={min}
          onChange={(value) => onChange(toNumberOrNull(value), max)}
          style={{ flex: 1, width: '100%' }}
        />
        <InputNumber
          size="small"
          min={0}
          precision={0}
          controls={false}
          placeholder="Maks"
          value={max}
          onChange={(value) => onChange(min, toNumberOrNull(value))}
          style={{ flex: 1, width: '100%' }}
        />
      </div>
      {rangeInvalid(min, max) ? (
        <Typography.Text type="danger" style={{ fontSize: 12 }}>
          Minimum melebihi maksimum.
        </Typography.Text>
      ) : null}
    </div>
  )
}

function FilterFields({
  filters,
  setFilters,
}: {
  filters: GajiKaryawanFilters
  setFilters: Dispatch<SetStateAction<GajiKaryawanFilters>>
}) {
  const patch = (partial: Partial<GajiKaryawanFilters>) => {
    setFilters((prev) => ({ ...prev, ...partial }))
  }

  return (
    <div style={{ width: 280, maxHeight: 'min(70vh, 520px)', overflowY: 'auto' }}>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        Saring data
      </Typography.Text>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 8 }}>
        <TextFilter
          label={FIELD_LABELS.karyawan_id}
          value={filters.karyawan_id}
          onChange={(karyawan_id) => patch({ karyawan_id })}
        />
        <TextFilter
          label={FIELD_LABELS.nama}
          value={filters.nama}
          onChange={(nama) => patch({ nama })}
        />
        <div>
          <Typography.Text style={{ fontSize: 12 }}>{FIELD_LABELS.level}</Typography.Text>
          <Checkbox.Group
            style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px', marginTop: 4 }}
            value={filters.level}
            options={LEVEL_OPTIONS}
            onChange={(vals) => patch({ level: vals as number[] })}
          />
        </div>
        <TextFilter
          label={FIELD_LABELS.jabatan}
          value={filters.jabatan}
          onChange={(jabatan) => patch({ jabatan })}
        />
        <TextFilter
          label={FIELD_LABELS.no_bpjs}
          value={filters.no_bpjs}
          onChange={(no_bpjs) => patch({ no_bpjs })}
        />
        <RangeFilter
          label={FIELD_LABELS.base_gaji}
          min={filters.baseMin}
          max={filters.baseMax}
          onChange={(baseMin, baseMax) => patch({ baseMin, baseMax })}
        />
        <RangeFilter
          label={FIELD_LABELS.gaji_bulanan}
          min={filters.bulananMin}
          max={filters.bulananMax}
          onChange={(bulananMin, bulananMax) => patch({ bulananMin, bulananMax })}
        />
        <RangeFilter
          label={FIELD_LABELS.target_gaji}
          min={filters.targetMin}
          max={filters.targetMax}
          onChange={(targetMin, targetMax) => patch({ targetMin, targetMax })}
        />
        <RangeFilter
          label={FIELD_LABELS.bca_transfer}
          min={filters.bcaMin}
          max={filters.bcaMax}
          onChange={(bcaMin, bcaMax) => patch({ bcaMin, bcaMax })}
        />
        <div>
          <Typography.Text style={{ fontSize: 12 }}>
            {FIELD_LABELS.absensi_dihitung}
          </Typography.Text>
          <Checkbox.Group
            style={{ display: 'flex', gap: 12, marginTop: 4 }}
            value={filters.absensi}
            options={ABSENSI_OPTIONS}
            onChange={(vals) => patch({ absensi: vals as Array<'ya' | 'tidak'> })}
          />
        </div>
        <Checkbox
          checked={filters.rateKosong}
          onChange={(event) => patch({ rateKosong: event.target.checked })}
        >
          {RATE_KOSONG_LABEL}
        </Checkbox>
        <Button
          size="small"
          disabled={countActiveFilters(filters) === 0}
          onClick={() => setFilters(emptyFilters())}
        >
          Reset
        </Button>
      </div>
    </div>
  )
}

function matchesFilters(row: GajiKaryawan, filters: GajiKaryawanFilters) {
  if (!includesText(row.karyawan_id, filters.karyawan_id)) return false
  if (!includesText(row.nama, filters.nama)) return false
  if (filters.level.length > 0 && !filters.level.includes(row.level)) return false
  if (!includesText(row.jabatan, filters.jabatan)) return false
  if (!includesText(row.no_bpjs, filters.no_bpjs)) return false
  if (!inRange(row.base_gaji, filters.baseMin, filters.baseMax)) return false
  if (!inRange(row.gaji_bulanan, filters.bulananMin, filters.bulananMax)) return false
  if (!inNullableRange(row.target_gaji, filters.targetMin, filters.targetMax)) return false
  if (!inNullableRange(row.bca_transfer, filters.bcaMin, filters.bcaMax)) return false
  if (filters.absensi.length === 1) {
    const wantsCounted = filters.absensi[0] === 'ya'
    if (row.absensi_dihitung !== wantsCounted) return false
  }
  if (filters.rateKosong && !needsRateLembur(row)) return false
  return true
}

export function GajiKaryawanTab() {
  const { message } = App.useApp()
  const { data, isLoading, isError } = useGajiKaryawan()
  const update = useUpdateGajiKaryawan()
  const [filters, setFilters] = useState<GajiKaryawanFilters>(emptyFilters)
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<GajiKaryawan | null>(null)
  const [form] = Form.useForm<GajiKaryawanFormValues>()
  const lemburDibayar = Form.useWatch('lembur_dibayar', form)
  const rateInputRef = useRef<GetRef<typeof InputNumber>>(null)
  const [focusRate, setFocusRate] = useState(false)

  const setFiltersAndResetPage: Dispatch<SetStateAction<GajiKaryawanFilters>> = (action) => {
    setFilters(action)
    setPage(1)
  }

  const filtered = useMemo(
    () => (data ?? []).filter((row) => matchesFilters(row, filters)),
    [data, filters],
  )
  const activeFilters = countActiveFilters(filters)
  const rateKosongCount = useMemo(() => (data ?? []).filter(needsRateLembur).length, [data])

  /** `focusRateLembur` puts the cursor in Rate Lembur, for the red icon. */
  const openEdit = (record: GajiKaryawan, focusRateLembur = false) => {
    setFocusRate(focusRateLembur)
    setEditing(record)
    form.setFieldsValue({
      nama: record.nama,
      level: record.level,
      jabatan: record.jabatan,
      no_bpjs: record.no_bpjs,
      base_gaji: record.base_gaji,
      gaji_bulanan: record.gaji_bulanan,
      target_gaji: record.target_gaji,
      bca_transfer: record.bca_transfer,
      absensi_dihitung: record.absensi_dihitung,
      lembur_dibayar: record.lembur_dibayar,
      rate_lembur: record.rate_lembur,
    })
  }

  const handleSubmit = async () => {
    if (editing == null) return
    let values: GajiKaryawanFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    try {
      await update.mutateAsync({
        karyawan_id: editing.karyawan_id,
        nama: values.nama.trim(),
        level: values.level,
        jabatan: (values.jabatan ?? '').trim(),
        no_bpjs: (values.no_bpjs ?? '').trim(),
        base_gaji: values.base_gaji ?? 0,
        gaji_bulanan: values.gaji_bulanan ?? 0,
        target_gaji: values.target_gaji ?? null,
        bca_transfer: values.bca_transfer ?? null,
        absensi_dihitung: values.absensi_dihitung,
        lembur_dibayar: values.lembur_dibayar,
        rate_lembur: values.lembur_dibayar ? (values.rate_lembur ?? 0) : 0,
      })
      message.success('Karyawan diperbarui')
      setEditing(null)
    } catch (err) {
      message.error(errorMessage(err))
    }
  }

  const columns: ColumnsType<GajiKaryawan> = [
    { title: FIELD_LABELS.karyawan_id, dataIndex: 'karyawan_id', width: 120 },
    {
      title: FIELD_LABELS.nama,
      dataIndex: 'nama',
      width: 200,
      render: (value: string, record) =>
        needsRateLembur(record) ? (
          <Space size={4}>
            <Tooltip title="Lembur dibayar, tetapi rate lembur masih 0. Klik untuk mengisi rate lembur.">
              <Button
                type="text"
                size="small"
                danger
                icon={<ExclamationCircleFilled />}
                aria-label={`Isi rate lembur untuk ${value}`}
                onClick={() => openEdit(record, true)}
              />
            </Tooltip>
            <span>{value}</span>
          </Space>
        ) : (
          value
        ),
    },
    { title: FIELD_LABELS.level, dataIndex: 'level', width: 80 },
    {
      title: FIELD_LABELS.jabatan,
      dataIndex: 'jabatan',
      width: 160,
      render: (value: string) => blank(value),
    },
    {
      title: FIELD_LABELS.no_bpjs,
      dataIndex: 'no_bpjs',
      width: 180,
      render: (value: string) => blank(value),
    },
    {
      title: FIELD_LABELS.base_gaji,
      dataIndex: 'base_gaji',
      width: 160,
      align: 'right',
      render: (value: number) => formatCurrency(value),
    },
    {
      title: FIELD_LABELS.gaji_bulanan,
      dataIndex: 'gaji_bulanan',
      width: 160,
      align: 'right',
      render: (value: number) => formatCurrency(value),
    },
    {
      title: FIELD_LABELS.target_gaji,
      dataIndex: 'target_gaji',
      width: 160,
      align: 'right',
      render: (value: number | null) => moneyOrBlank(value),
    },
    {
      title: FIELD_LABELS.bca_transfer,
      dataIndex: 'bca_transfer',
      width: 160,
      align: 'right',
      render: (value: number | null) => moneyOrBlank(value),
    },
    {
      title: FIELD_LABELS.absensi_dihitung,
      dataIndex: 'absensi_dihitung',
      width: 150,
      render: (value: boolean) => (value ? 'Ya' : 'Tidak'),
    },
    {
      title: FIELD_LABELS.lembur_dibayar,
      dataIndex: 'lembur_dibayar',
      width: 140,
      render: (value: boolean) => (value ? 'Ya' : 'Tidak'),
    },
    {
      title: FIELD_LABELS.rate_lembur,
      dataIndex: 'rate_lembur',
      width: 170,
      align: 'right',
      render: (value: number, record) => {
        if (!record.lembur_dibayar) return '—'
        return needsRateLembur(record) ? (
          <Typography.Text type="danger">{formatCurrency(value)}</Typography.Text>
        ) : (
          formatCurrency(value)
        )
      },
    },
    {
      key: 'aksi',
      title: 'Aksi',
      width: 90,
      fixed: 'right',
      render: (_, record) => (
        <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(record)}>
          Edit
        </Button>
      ),
    },
  ]

  if (isError) {
    return <Alert type="error" showIcon message="Gagal memuat daftar karyawan." />
  }

  return (
    <>
      {rateKosongCount > 0 ? (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message={`${rateKosongCount} karyawan lembur dibayar, tetapi rate lembur masih 0`}
          description="Lembur mereka tidak dibayar sampai rate lembur diisi. Klik Edit pada karyawan bertanda merah, lalu isi Rate Lembur."
          action={
            filters.rateKosong ? null : (
              <Button
                size="small"
                danger
                onClick={() => setFiltersAndResetPage((prev) => ({ ...prev, rateKosong: true }))}
              >
                Tampilkan
              </Button>
            )
          }
        />
      ) : null}

      <Space wrap style={{ marginBottom: 16 }}>
        <Badge count={activeFilters} size="small">
          <Popover
            trigger="click"
            placement="bottomLeft"
            content={<FilterFields filters={filters} setFilters={setFiltersAndResetPage} />}
          >
            <Button icon={<FilterOutlined />}>Filter</Button>
          </Popover>
        </Badge>
      </Space>

      {activeFilters > 0 ? (
        <Space wrap size={[4, 8]} style={{ marginTop: -8, marginBottom: 16 }}>
          {filters.karyawan_id.trim() ? (
            <Tag
              closable
              onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, karyawan_id: '' }))}
            >
              {FIELD_LABELS.karyawan_id}: {filters.karyawan_id.trim()}
            </Tag>
          ) : null}
          {filters.nama.trim() ? (
            <Tag closable onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, nama: '' }))}>
              {FIELD_LABELS.nama}: {filters.nama.trim()}
            </Tag>
          ) : null}
          {filters.level.length > 0 ? (
            <Tag
              closable
              onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, level: [] }))}
            >
              {FIELD_LABELS.level}: {[...filters.level].sort((a, b) => a - b).join(', ')}
            </Tag>
          ) : null}
          {filters.jabatan.trim() ? (
            <Tag
              closable
              onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, jabatan: '' }))}
            >
              {FIELD_LABELS.jabatan}: {filters.jabatan.trim()}
            </Tag>
          ) : null}
          {filters.no_bpjs.trim() ? (
            <Tag
              closable
              onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, no_bpjs: '' }))}
            >
              {FIELD_LABELS.no_bpjs}: {filters.no_bpjs.trim()}
            </Tag>
          ) : null}
          {filters.baseMin != null || filters.baseMax != null ? (
            <Tag
              closable
              onClose={() =>
                setFiltersAndResetPage((prev) => ({ ...prev, baseMin: null, baseMax: null }))
              }
            >
              {FIELD_LABELS.base_gaji}: {rangeLabel(filters.baseMin, filters.baseMax, formatCurrency)}
            </Tag>
          ) : null}
          {filters.bulananMin != null || filters.bulananMax != null ? (
            <Tag
              closable
              onClose={() =>
                setFiltersAndResetPage((prev) => ({
                  ...prev,
                  bulananMin: null,
                  bulananMax: null,
                }))
              }
            >
              {FIELD_LABELS.gaji_bulanan}:{' '}
              {rangeLabel(filters.bulananMin, filters.bulananMax, formatCurrency)}
            </Tag>
          ) : null}
          {filters.targetMin != null || filters.targetMax != null ? (
            <Tag
              closable
              onClose={() =>
                setFiltersAndResetPage((prev) => ({
                  ...prev,
                  targetMin: null,
                  targetMax: null,
                }))
              }
            >
              {FIELD_LABELS.target_gaji}:{' '}
              {rangeLabel(filters.targetMin, filters.targetMax, formatCurrency)}
            </Tag>
          ) : null}
          {filters.bcaMin != null || filters.bcaMax != null ? (
            <Tag
              closable
              onClose={() =>
                setFiltersAndResetPage((prev) => ({
                  ...prev,
                  bcaMin: null,
                  bcaMax: null,
                }))
              }
            >
              {FIELD_LABELS.bca_transfer}:{' '}
              {rangeLabel(filters.bcaMin, filters.bcaMax, formatCurrency)}
            </Tag>
          ) : null}
          {filters.absensi.length > 0 ? (
            <Tag
              closable
              onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, absensi: [] }))}
            >
              {FIELD_LABELS.absensi_dihitung}:{' '}
              {filters.absensi.map((value) => (value === 'ya' ? 'Ya' : 'Tidak')).join(', ')}
            </Tag>
          ) : null}
          {filters.rateKosong ? (
            <Tag
              closable
              onClose={() => setFiltersAndResetPage((prev) => ({ ...prev, rateKosong: false }))}
            >
              {RATE_KOSONG_LABEL}
            </Tag>
          ) : null}
          <Button type="link" size="small" onClick={() => setFiltersAndResetPage(emptyFilters())}>
            Reset
          </Button>
        </Space>
      ) : null}

      <Table<GajiKaryawan>
        rowKey="karyawan_id"
        size="small"
        loading={isLoading}
        dataSource={filtered}
        columns={columns}
        pagination={{
          current: page,
          pageSize: 20,
          showSizeChanger: false,
          onChange: setPage,
        }}
        scroll={{ x: true }}
        locale={{
          emptyText:
            (data?.length ?? 0) > 0 ? 'Tidak ada karyawan yang cocok.' : 'Tidak ada data',
        }}
      />

      <Modal
        title="Edit Karyawan"
        open={editing != null}
        onCancel={() => setEditing(null)}
        destroyOnHidden
        width={760}
        afterOpenChange={(open) => {
          if (open && focusRate) rateInputRef.current?.focus()
        }}
        footer={
          <Space>
            <Button onClick={() => setEditing(null)}>Batal</Button>
            <Button type="primary" loading={update.isPending} onClick={handleSubmit}>
              Simpan
            </Button>
          </Space>
        }
      >
        <Form form={form} layout="vertical" requiredMark="optional" onFinish={handleSubmit}>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item label={FIELD_LABELS.karyawan_id}>
                <Input value={editing?.karyawan_id} disabled />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="nama"
                label={FIELD_LABELS.nama}
                rules={[
                  { required: true, whitespace: true, message: 'Nama wajib diisi' },
                  { max: 128, message: 'Maksimal 128 karakter' },
                ]}
              >
                <Input maxLength={128} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="level"
                label={FIELD_LABELS.level}
                rules={[{ required: true, message: 'Level wajib dipilih' }]}
              >
                <Select options={LEVEL_OPTIONS} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="jabatan"
                label={FIELD_LABELS.jabatan}
                rules={[{ max: 128, message: 'Maksimal 128 karakter' }]}
              >
                <Input maxLength={128} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="no_bpjs"
                label={FIELD_LABELS.no_bpjs}
                rules={[{ max: 16, message: 'Maksimal 16 karakter' }]}
              >
                <Input maxLength={16} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="absensi_dihitung"
                label={FIELD_LABELS.absensi_dihitung}
                valuePropName="checked"
              >
                <Switch checkedChildren="Ya" unCheckedChildren="Tidak" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="base_gaji"
                label={FIELD_LABELS.base_gaji}
                rules={[integerRule('Base gaji')]}
              >
                <InputNumber min={0} precision={0} controls={false} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="gaji_bulanan"
                label={FIELD_LABELS.gaji_bulanan}
                rules={[integerRule('Gaji bulanan')]}
              >
                <InputNumber min={0} precision={0} controls={false} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="target_gaji"
                label={FIELD_LABELS.target_gaji}
                rules={[optionalIntegerRule('Target gaji')]}
              >
                <InputNumber min={0} precision={0} controls={false} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="bca_transfer"
                label={FIELD_LABELS.bca_transfer}
                rules={[optionalIntegerRule('BCA transfer')]}
              >
                <InputNumber min={0} precision={0} controls={false} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>

          <Divider titlePlacement="start" style={{ marginTop: 0 }}>
            Lembur
          </Divider>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item
                name="lembur_dibayar"
                label={FIELD_LABELS.lembur_dibayar}
                valuePropName="checked"
                extra="Hanya bisa dinyalakan jika akumulasi lembur 0."
              >
                <Switch
                  checkedChildren="Ya"
                  unCheckedChildren="Tidak"
                  onChange={(checked) => {
                    if (!checked) form.setFieldValue('rate_lembur', 0)
                  }}
                />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="rate_lembur"
                label={FIELD_LABELS.rate_lembur}
                rules={[integerRule('Rate lembur')]}
                extra={
                  lemburDibayar
                    ? 'Gaji lembur = jam lembur × rate lembur. Rate 0 berarti lembur tidak dibayar.'
                    : 'Harus 0 karena lembur tidak dibayar.'
                }
              >
                <InputNumber
                  ref={rateInputRef}
                  min={0}
                  precision={0}
                  controls={false}
                  disabled={!lemburDibayar}
                  style={{ width: '100%' }}
                />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>
    </>
  )
}
